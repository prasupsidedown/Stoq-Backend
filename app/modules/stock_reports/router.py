import uuid

from fastapi import APIRouter

from app.core.db import Db
from app.core.schemas import NOT_IMPLEMENTED, READ, WRITE, IdempotencyKey, not_implemented
from app.core.security import CurrentUser, StoreOrSales, SupervisorUser
from app.modules.stock_reports import service
from app.modules.stock_reports.schemas import (
    ReportStatus,
    ReviewReportIn,
    StockReportIn,
    StockReportOut,
)

router = APIRouter(prefix="/stock-reports", tags=["Laporan stok"])


@router.get(
    "",
    summary="Daftar laporan stok, terbaru lebih dulu (S02, S07, S09)",
    description="Toko melihat laporan tokonya, sales melihat laporan buatannya, "
    "supervisor melihat semua.",
    **READ,
)
def list_stock_reports(
    user: CurrentUser,
    db: Db,
    store_id: uuid.UUID | None = None,
    status: ReportStatus | None = None,
) -> list[StockReportOut]:
    return service.list_reports(db, user, store_id, status)


@router.post(
    "",
    summary="Kirim laporan stok (S02, S07)",
    status_code=201,
    description="Laporan masuk antrean validasi dan tidak langsung mengubah stok tercatat.",
    **WRITE,
)
def create_stock_report(
    body: StockReportIn, user: StoreOrSales, db: Db, idempotency_key: IdempotencyKey
) -> StockReportOut:
    return service.create_report(db, user, body, idempotency_key)


@router.post(
    "/{report_id}/review",
    summary="Validasi atau tolak laporan (S09)",
    description="Laporan usang ditolak dengan `409 STALE_VERSION`; minta laporan terbaru.",
    **NOT_IMPLEMENTED,
)
def review_stock_report(
    report_id: uuid.UUID, body: ReviewReportIn, user: SupervisorUser
) -> StockReportOut:
    raise not_implemented()
