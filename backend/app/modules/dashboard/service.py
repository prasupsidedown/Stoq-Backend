"""Angka dashboard selalu dihitung dari database saat diminta; tidak ada yang disimpan."""

from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, joinedload

from app.models import (
    Assignment,
    Product,
    Proposal,
    Route,
    SalesInventory,
    StoreVisit,
    User,
    WarehouseInventory,
)
from app.modules.agent.planner import OPEN_REQUESTS
from app.modules.assignments.service import visible_assignments
from app.modules.dashboard.schemas import (
    AttentionOut,
    DashboardOut,
    FieldActivityOut,
    SalesMonitoringOut,
    SalesStockOut,
    StockMonitoringOut,
    StoreStockOut,
    WarehouseItemOut,
    WarehouseStockOut,
)
from app.modules.sales.service import tasks_today
from app.modules.stock_reports.service import list_reports
from app.modules.stores.service import accessible_stores, build_inventories

RECENT = 20

RETURN_UNITS = text("""
    select coalesce(sum(i.planned_qty), 0)
    from assignments a join assignment_items i on i.assignment_id = a.id
    join users u on u.id = a.sales_id
    where u.organization_id = :org and a.type = 'return_pickup' and a.status = 'assigned'
""")
# Rencana aktif yang akan mengisi suatu produk di suatu toko.
ACTIVE_PLANS = text("""
    select t.destination_store_id, i.product_id, p.id
    from proposals p join routes r on r.id = p.route_id
    join proposal_tasks t on t.proposal_id = p.id and t.revision = p.revision
    join proposal_task_items i on i.task_id = t.id
    where r.organization_id = :org and t.destination_store_id is not null
      and p.status in ('pending_approval', 'approved', 'needs_revision')
""")


def dashboard(db: Session, user: User) -> DashboardOut:
    org = {"org": user.organization_id}
    routes = select(Route.id).where(Route.organization_id == user.organization_id)
    pending = select(func.count()).where(
        Proposal.route_id.in_(routes), Proposal.status == "pending_approval"
    )
    discrepancies = visible_assignments(user).where(
        Assignment.status == "received_with_discrepancy",
        Assignment.discrepancy_reviewed_at.is_(None),
    )
    stock = stock_monitoring(db, user)
    # Sama dengan yang dibaca agent: masih ada jumlah yang belum menjadi penugasan.
    waiting = {row.request_id for row in db.execute(OPEN_REQUESTS, org) if row.qty > 0}
    return DashboardOut(
        area=user.organization.area,
        pending_proposals=db.scalar(pending),
        pending_reports=len(list_reports(db, user, None, "pending")),
        total_units=stock.total_units,
        open_requests=len(waiting),
        tasks_today=tasks_today(db, user),
        scheduled_return_units=db.scalar(RETURN_UNITS, org),
        low_stock_items=len(stock.needs_attention),
        unreviewed_discrepancies=db.scalar(
            select(func.count()).select_from(discrepancies.subquery())
        ),
    )


def _latest(times: Iterable[datetime]) -> datetime:
    return max(times, default=datetime.now(UTC))


def stock_monitoring(db: Session, user: User) -> StockMonitoringOut:
    organization = user.organization
    warehouse = db.scalars(
        select(WarehouseInventory)
        .join(WarehouseInventory.product)
        .where(Product.organization_id == organization.id)
        .options(joinedload(WarehouseInventory.product))
        .order_by(Product.name)
    ).all()
    sales = db.execute(
        select(
            User.id,
            User.name,
            func.coalesce(func.sum(SalesInventory.recorded_qty), 0).label("units"),
            func.max(SalesInventory.updated_at).label("updated_at"),
        )
        .outerjoin(SalesInventory, SalesInventory.sales_id == User.id)
        .where(User.organization_id == organization.id, User.role == "sales", User.active)
        .group_by(User.id)
        .order_by(User.name)
    ).all()
    stores = build_inventories(db, db.scalars(accessible_stores(user)).all())
    stores.sort(key=lambda row: row.store.name)
    plans = {
        (store, product): proposal
        for store, product, proposal in db.execute(ACTIVE_PLANS, {"org": organization.id})
    }
    attention = [
        AttentionOut(
            store={"id": row.store.id, "name": row.store.name},
            product=item.product,
            recorded_qty=item.recorded_qty,
            reorder_point=item.reorder_point,
            stock_status=item.stock_status,
            proposal_id=plans.get((row.store.id, item.product.id)),
        )
        for row in stores
        for item in row.items
        if item.stock_status != "ok"
    ]
    # Yang habis tampil lebih dulu.
    attention.sort(key=lambda row: row.stock_status != "empty")

    on_hand = sum(row.on_hand for row in warehouse)
    carried = sum(row.units for row in sales)
    times = [row.updated_at for row in warehouse]
    times += [row.updated_at for row in sales if row.updated_at]
    times += [item.updated_at for row in stores for item in row.items]
    return StockMonitoringOut(
        total_units=on_hand + carried + sum(row.total_units for row in stores),
        updated_at=_latest(times),
        warehouse=WarehouseStockOut(
            name=organization.warehouse_name,
            total_units=on_hand,
            items=[
                WarehouseItemOut(
                    product=row.product,
                    on_hand=row.on_hand,
                    reserved=row.reserved,
                    available=row.on_hand - row.reserved,
                    returned=row.returned_qty,
                )
                for row in warehouse
            ],
        ),
        sales=[
            SalesStockOut(sales={"id": row.id, "name": row.name}, total_units=row.units)
            for row in sales
        ],
        stores=[
            StoreStockOut(
                store={"id": row.store.id, "name": row.store.name},
                total_units=row.total_units,
                low_stock_count=row.low_stock_count,
            )
            for row in stores
        ],
        needs_attention=attention,
    )


def sales_monitoring(db: Session, user: User) -> SalesMonitoringOut:
    """Kegiatan lapangan terbaru: perubahan status tugas dan kunjungan toko."""
    changed = func.greatest(
        Assignment.created_at,
        Assignment.shipped_at,
        Assignment.arrived_at,
        Assignment.completed_at,
        Assignment.failed_at,
    )
    tasks = db.execute(
        visible_assignments(user)
        .add_columns(changed)
        .options(
            joinedload(Assignment.sales),
            joinedload(Assignment.source_store),
            joinedload(Assignment.destination_store),
        )
        .order_by(changed.desc(), Assignment.number.desc())
        .limit(RECENT)
    ).all()
    colleagues = select(User.id).where(User.organization_id == user.organization_id)
    visits = db.scalars(
        select(StoreVisit)
        .where(StoreVisit.sales_id.in_(colleagues))
        .options(joinedload(StoreVisit.store), joinedload(StoreVisit.sales))
        .order_by(StoreVisit.visited_at.desc(), StoreVisit.id)
        .limit(RECENT)
    ).all()
    recent = [
        (
            time,
            FieldActivityOut(
                sales=row.sales,
                type=row.type,
                store=row.store,
                status=row.status,
                scheduled_start=row.scheduled_start,
                scheduled_end=row.scheduled_end,
                assignment_id=row.id,
            ),
        )
        for row, time in tasks
    ]
    recent += [
        (
            row.visited_at,
            FieldActivityOut(
                sales=row.sales,
                type="visit",
                store=row.store,
                status=None,
                scheduled_start=None,
                scheduled_end=None,
                assignment_id=None,
            ),
        )
        for row in visits
    ]
    recent.sort(key=lambda entry: entry[0], reverse=True)
    return SalesMonitoringOut(
        tasks_today=tasks_today(db, user), recent=[activity for _, activity in recent[:RECENT]]
    )
