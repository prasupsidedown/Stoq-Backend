import uuid

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.errors import AppError
from app.models import StockReport, StockReportItem, Store, User
from app.modules.stock_reports.schemas import ReportStatus, StockReportIn, StockReportOut
from app.modules.stores.service import accessible_stores, get_store, get_store_stock


def _query() -> Select[tuple[StockReport]]:
    return select(StockReport).options(
        joinedload(StockReport.store),
        joinedload(StockReport.reporter),
        selectinload(StockReport.items).joinedload(StockReportItem.product),
    )


def list_reports(
    db: Session, user: User, store_id: uuid.UUID | None, status: ReportStatus | None
) -> list[StockReportOut]:
    stores = accessible_stores(user).with_only_columns(Store.id)
    query = _query().where(StockReport.store_id.in_(stores))
    if user.role == "sales":
        query = query.where(StockReport.reporter_id == user.id)
    if store_id:
        query = query.where(StockReport.store_id == store_id)
    if status:
        query = query.where(StockReport.status == status)
    reports = db.scalars(query.order_by(StockReport.observed_at.desc(), StockReport.id))
    return [StockReportOut.model_validate(report) for report in reports]


def create_report(db: Session, user: User, body: StockReportIn, key: uuid.UUID) -> StockReportOut:
    """Simpan observasi saja. Stok tercatat baru berubah setelah supervisor memvalidasi."""
    store = get_store(db, user, body.store_id)
    observed = {item.product_id: item.actual_qty for item in body.items}
    stock = get_store_stock(db, store.id, observed)

    report_id = db.scalar(
        insert(StockReport)
        .values(
            id=uuid.uuid4(),
            store_id=store.id,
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
    if (report.store_id, stored, report.note) != (store.id, observed, body.note):
        raise AppError(
            409, "IDEMPOTENCY_KEY_REUSED", "Idempotency-Key sudah dipakai untuk isi yang berbeda."
        )
    return StockReportOut.model_validate(report)
