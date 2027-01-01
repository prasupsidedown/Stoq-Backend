import uuid
from collections.abc import Collection

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError
from app.models import Assignment, Product, SalesInventory, User
from app.modules.assignments.schemas import AssignmentOut
from app.modules.assignments.service import (
    FINISHED_BY_SALES,
    WAITING_FOR_SALES,
    build_assignments,
    today,
    visible_assignments,
    worked_on,
)
from app.modules.auth.schemas import RouteRef
from app.modules.sales.schemas import (
    CarriedItemOut,
    CarriedStockOut,
    SalesDashboardOut,
    TaskProgress,
)


def get_carried_stock(
    db: Session, user: User, product_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, SalesInventory]:
    """Baris stok bawaan untuk produk yang diminta; tolak produk yang tidak dibawa sales ini."""
    rows = db.scalars(
        select(SalesInventory).where(
            SalesInventory.sales_id == user.id, SalesInventory.product_id.in_(product_ids)
        )
    )
    stock = {row.product_id: row for row in rows}
    unknown = [str(id_) for id_ in product_ids if id_ not in stock]
    if unknown:
        raise AppError(
            422,
            "INVALID_PRODUCT",
            "Ada produk yang tidak ada di stok bawaan Anda.",
            {"product_ids": unknown},
        )
    return stock


def carried_stock(db: Session, user: User) -> CarriedStockOut:
    rows = db.scalars(
        select(SalesInventory)
        .join(SalesInventory.product)
        .where(SalesInventory.sales_id == user.id)
        .options(joinedload(SalesInventory.product))
        .order_by(Product.name)
    ).all()
    return CarriedStockOut(
        total_units=sum(row.recorded_qty for row in rows),
        items=[CarriedItemOut.model_validate(row) for row in rows],
    )


def tasks_today(db: Session, user: User) -> TaskProgress:
    """Tugas yang dituntaskan hari ini ikut dihitung walau jadwalnya hari lain.

    Tugas gagal ikut total tetapi tidak dihitung selesai.
    """
    tasks = visible_assignments(user).where(worked_on(today())).subquery()
    total, done = db.execute(
        select(
            func.count(), func.count().filter(tasks.c.status.in_(FINISHED_BY_SALES))
        ).select_from(tasks)
    ).one()
    return TaskProgress(done=done, total=total)


def _next_assignment(db: Session, user: User) -> AssignmentOut | None:
    waiting = visible_assignments(user).where(Assignment.status.in_(WAITING_FOR_SALES))
    order = Assignment.scheduled_start, Assignment.number
    return next(iter(build_assignments(db, waiting.order_by(*order), limit=1)), None)


def dashboard(db: Session, user: User) -> SalesDashboardOut:
    carried = select(func.coalesce(func.sum(SalesInventory.recorded_qty), 0)).where(
        SalesInventory.sales_id == user.id
    )
    return SalesDashboardOut(
        route=RouteRef.model_validate(user.route) if user.route else None,
        tasks_today=tasks_today(db, user),
        next_assignment=_next_assignment(db, user),
        carried_units=db.scalar(carried),
    )
