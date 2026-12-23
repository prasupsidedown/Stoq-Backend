import uuid
from collections.abc import Collection, Sequence

from sqlalchemy import Select, func, select, text
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError, not_found
from app.models import SalesStore, StockReport, StockReportItem, Store, StoreInventory, User
from app.modules.stores.schemas import (
    EligibleSalesOut,
    InventoryItemOut,
    ObservationOut,
    ProductRef,
    StoreInventoryOut,
    StoreOut,
)


def accessible_stores(user: User) -> Select[tuple[Store]]:
    """Satu-satunya aturan kepemilikan toko; semua modul harus lewat fungsi ini."""
    query = select(Store).where(Store.organization_id == user.organization_id, Store.active)
    if user.role == "supervisor":
        return query
    if user.role == "sales":
        mine = select(SalesStore.store_id).where(SalesStore.sales_id == user.id)
        return query.where(Store.id.in_(mine))
    return query.where(Store.store_user_id == user.id)


def get_store(db: Session, user: User, store_id: uuid.UUID) -> Store:
    store = db.scalar(accessible_stores(user).where(Store.id == store_id))
    if store is None:
        raise not_found("Toko tidak ditemukan.")
    return store


def get_own_store(db: Session, user: User) -> Store:
    store = db.scalar(accessible_stores(user))
    if store is None:
        raise AppError(403, "STORE_NOT_ASSIGNED", "Akun ini belum terhubung ke toko aktif.")
    return store


def get_store_stock(
    db: Session, store_id: uuid.UUID, product_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, StoreInventory]:
    """Baris stok untuk produk yang diminta; tolak produk yang tidak dititipkan di toko ini."""
    rows = db.scalars(
        select(StoreInventory).where(
            StoreInventory.store_id == store_id, StoreInventory.product_id.in_(product_ids)
        )
    )
    stock = {row.product_id: row for row in rows}
    unknown = [str(id_) for id_ in product_ids if id_ not in stock]
    if unknown:
        raise AppError(
            422,
            "INVALID_PRODUCT",
            "Ada produk yang tidak tersedia di toko ini.",
            {"product_ids": unknown},
        )
    return stock


def _stock_status(row: StoreInventory) -> str:
    if row.recorded_qty == 0:
        return "empty"
    return "low" if row.recorded_qty <= row.reorder_point else "ok"


def build_inventories(db: Session, stores: Sequence[Store]) -> list[StoreInventoryOut]:
    store_ids = [store.id for store in stores]
    rows = db.scalars(
        select(StoreInventory)
        .where(StoreInventory.store_id.in_(store_ids))
        .options(joinedload(StoreInventory.product))
    ).all()
    # distinct on: laporan pending terbaru untuk setiap pasangan toko-produk.
    latest = db.execute(
        select(StockReport, StockReportItem)
        .join(StockReportItem, StockReportItem.report_id == StockReport.id)
        .where(StockReport.store_id.in_(store_ids), StockReport.status == "pending")
        .ext(distinct_on(StockReport.store_id, StockReportItem.product_id))
        .order_by(
            StockReport.store_id,
            StockReportItem.product_id,
            StockReport.observed_at.desc(),
            StockReport.id,
        )
    ).all()
    observations = {(report.store_id, item.product_id): (report, item) for report, item in latest}

    items: dict[uuid.UUID, list[InventoryItemOut]] = {id_: [] for id_ in store_ids}
    for row in sorted(rows, key=lambda row: row.product.name):
        observation = None
        if found := observations.get((row.store_id, row.product_id)):
            report, item = found
            observation = ObservationOut(
                report_id=report.id,
                actual_qty=item.actual_qty,
                source=report.source,
                observed_at=report.observed_at,
                is_stale=item.base_inventory_version != row.version,
            )
        items[row.store_id].append(
            InventoryItemOut(
                product=ProductRef.model_validate(row.product),
                recorded_qty=row.recorded_qty,
                reorder_point=row.reorder_point,
                target_stock=row.target_stock,
                stock_status=_stock_status(row),
                updated_at=row.updated_at,
                latest_observation=observation,
            )
        )
    return [
        StoreInventoryOut(
            store=StoreOut.model_validate(store),
            total_products=len(items[store.id]),
            total_units=sum(item.recorded_qty for item in items[store.id]),
            low_stock_count=sum(item.stock_status != "ok" for item in items[store.id]),
            items=items[store.id],
        )
        for store in stores
    ]


def list_eligible_sales(db: Session, store: Store) -> list[EligibleSalesOut]:
    """Sales aktif yang menangani toko ini, beban tugas paling ringan lebih dulu."""
    active = (
        select(func.count())
        .select_from(text("assignments a"))
        .where(text("a.sales_id = users.id and a.status in ('assigned', 'shipped')"))
        .correlate(User)
        .scalar_subquery()
    )
    rows = db.execute(
        select(User.id, User.name, active.label("active_assignments"))
        .join(SalesStore, SalesStore.sales_id == User.id)
        .where(SalesStore.store_id == store.id, User.active, User.role == "sales")
        .order_by(active, User.name)
    )
    return [EligibleSalesOut.model_validate(row) for row in rows]
