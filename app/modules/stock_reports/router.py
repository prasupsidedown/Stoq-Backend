import uuid

from fastapi import APIRouter

from app.core.schemas import NOT_IMPLEMENTED, IdempotencyKey, not_implemented
from app.core.security import CurrentUser, StoreOrSales, SupervisorUser
from app.modules.stock_reports.schemas import (
    ReportStatus,
    ReviewReportIn,
    StockReportIn,
    StockReportOut,
)

router = APIRouter(prefix="/stock-reports", tags=["Laporan stok"])


@router.get("", summary="Daftar laporan stok (S02, S07, S09)", **NOT_IMPLEMENTED)
def list_stock_reports(
    user: CurrentUser, store_id: uuid.UUID | None = None, status: ReportStatus | None = None
) -> list[StockReportOut]:
    raise not_implemented()


@router.post("", summary="Kirim laporan stok (S02, S07)", status_code=201, **NOT_IMPLEMENTED)
def create_stock_report(
    body: StockReportIn, user: StoreOrSales, idempotency_key: IdempotencyKey
) -> StockReportOut:
    raise not_implemented()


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
