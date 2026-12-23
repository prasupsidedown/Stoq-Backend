import uuid
from collections.abc import Collection, Mapping

from sqlalchemy import Select, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload, selectinload, undefer

from app.core.audit import log_event
from app.core.errors import AppError, idempotency_key_reused, not_found
from app.models import (
    SalesInventory,
    StockReport,
    StockReportItem,
    StockReportPhoto,
    Store,
    StoreInventory,
    User,
)
from app.modules.sales.service import get_carried_stock
from app.modules.stock_reports.photos import Photo
from app.modules.stock_reports.schemas import ReportStatus, StockReportIn, StockReportOut
from app.modules.stores.service import (
    accessible_stores,
    get_own_store,
    get_store,
    get_store_stock,
)


def _query() -> Select[tuple[StockReport]]:
    return select(StockReport).options(
        joinedload(StockReport.store),
        joinedload(StockReport.reporter),
        selectinload(StockReport.items).joinedload(StockReportItem.product),
        selectinload(StockReport.photos),
    )


def _visible(user: User) -> Select[tuple[StockReport]]:
    """Laporan yang boleh dilihat pengguna ini."""
    stores = accessible_stores(user).with_only_columns(Store.id)
    in_stores = StockReport.store_id.in_(stores)
    if user.role == "store":
        return _query().where(in_stores)
    # Laporan stok bawaan tidak punya toko, jadi hak aksesnya mengikuti pelapor.
    visible = _query().where(or_(in_stores, StockReport.store_id.is_(None)))
    if user.role == "sales":
        return visible.where(StockReport.reporter_id == user.id)
    colleagues = select(User.id).where(User.organization_id == user.organization_id)
    return visible.where(StockReport.reporter_id.in_(colleagues))


def list_reports(
    db: Session, user: User, store_id: uuid.UUID | None, status: ReportStatus | None
) -> list[StockReportOut]:
    query = _visible(user)
    if store_id:
        query = query.where(StockReport.store_id == store_id)
    if status:
        query = query.where(StockReport.status == status)
    reports = db.scalars(query.order_by(StockReport.observed_at.desc(), StockReport.id))
    return [StockReportOut.model_validate(report) for report in reports]


def _resolve_stock(
    db: Session, user: User, store_id: uuid.UUID | None, product_ids: Collection[uuid.UUID]
) -> tuple[Store | None, Mapping[uuid.UUID, StoreInventory | SalesInventory]]:
    if store_id is None and user.role == "sales":
        return None, get_carried_stock(db, user, product_ids)
    store = get_store(db, user, store_id) if store_id else get_own_store(db, user)
    return store, get_store_stock(db, store.id, product_ids)


def create_report(db: Session, user: User, body: StockReportIn, key: uuid.UUID) -> StockReportOut:
    """Simpan observasi saja. Stok tercatat baru berubah setelah supervisor memvalidasi."""
    observed = {item.product_id: item.actual_qty for item in body.items}
    store, stock = _resolve_stock(db, user, body.store_id, observed)
    store_id = store.id if store else None

    report_id = db.scalar(
        insert(StockReport)
        .values(
            id=uuid.uuid4(),
            store_id=store_id,
            reporter_id=user.id,
            source=user.role,
            note=body.note,
            idempotency_key=key,
        )
        .on_conflict_do_nothing(index_elements=["reporter_id", "idempotency_key"])
        .returning(StockReport.id)
    )
    if report_id:
        db.execute(
            insert(StockReportItem),
            [
                {
                    "report_id": report_id,
                    "product_id": product_id,
                    "actual_qty": qty,
                    "recorded_qty": stock[product_id].recorded_qty,
                    "base_inventory_version": stock[product_id].version,
                }
                for product_id, qty in observed.items()
            ],
        )
    report = db.scalars(
        _query().where(StockReport.reporter_id == user.id, StockReport.idempotency_key == key)
    ).one()
    stored = {item.product_id: item.actual_qty for item in report.items}
    if (report.store_id, stored, report.note) != (store_id, observed, body.note):
        raise idempotency_key_reused()
    if report_id:
        log_event(
            db,
            user,
            report,
            "submitted",
            title="Laporan stok",
            description=f"{store.name if store else 'Stok bawaan'} · {len(observed)} produk",
        )
    return StockReportOut.model_validate(report)


def save_photo(
    db: Session, user: User, report_id: uuid.UUID, position: int, photo: Photo
) -> StockReportOut:
    # Kunci laporan supaya foto tidak berubah bersamaan dengan review supervisor.
    report = db.scalar(
        select(StockReport)
        .where(StockReport.id == report_id, StockReport.reporter_id == user.id)
        .with_for_update()
    )
    if report is None:
        raise not_found("Laporan tidak ditemukan.")
    if report.status != "pending":
        raise AppError(409, "REPORT_ALREADY_REVIEWED", "Laporan ini sudah ditinjau supervisor.")
    values = {"content_type": photo.content_type, "content": photo.content}
    db.execute(
        insert(StockReportPhoto)
        .values(report_id=report_id, position=position, **values)
        .on_conflict_do_update(index_elements=["report_id", "position"], set_=values)
    )
    return StockReportOut.model_validate(report)


def get_photo(db: Session, user: User, report_id: uuid.UUID, position: int) -> StockReportPhoto:
    visible = _visible(user).with_only_columns(StockReport.id)
    photo = db.scalar(
        select(StockReportPhoto)
        .where(
            StockReportPhoto.report_id == report_id,
            StockReportPhoto.report_id.in_(visible),
            StockReportPhoto.position == position,
        )
        .options(undefer(StockReportPhoto.content))
    )
    if photo is None:
        raise not_found("Foto tidak ditemukan.")
    return photo
