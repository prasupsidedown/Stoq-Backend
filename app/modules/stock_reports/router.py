import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Path, Response

from app.core.db import Db
from app.core.schemas import READ, WRITE, IdempotencyKey, errors
from app.core.security import CurrentUser, StoreOrSales, SupervisorUser
from app.modules.agent import service as agent
from app.modules.stock_reports import service
from app.modules.stock_reports.photos import MAX_BYTES, MEDIA_TYPES, UploadedPhoto
from app.modules.stock_reports.schemas import (
    ReportStatus,
    ReviewReportIn,
    StockReportIn,
    StockReportOut,
)

router = APIRouter(prefix="/stock-reports", tags=["Laporan stok"])

Position = Annotated[int, Path(ge=1, le=3)]
BINARY = {
    media_type: {"schema": {"type": "string", "format": "binary"}} for media_type in MEDIA_TYPES
}


@router.get(
    "",
    summary="Daftar laporan stok, terbaru lebih dulu",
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
    summary="Kirim laporan stok (Toko: Konfirmasi Stok Sisa, Sales 03)",
    status_code=201,
    description="Laporan masuk antrean validasi dan tidak langsung mengubah stok tercatat.",
    **WRITE,
)
def create_stock_report(
    body: StockReportIn,
    user: StoreOrSales,
    db: Db,
    idempotency_key: IdempotencyKey,
    background: BackgroundTasks,
) -> StockReportOut:
    report = service.create_report(db, user, body, idempotency_key)
    store_id = report.store.id if report.store else None
    agent.auto_run(db, background, user, store_id, "stock_report")
    return report


@router.put(
    "/{report_id}/photos/{position}",
    summary="Unggah atau ganti foto lampiran (Sales 03)",
    description=f"Kirim isi file langsung sebagai body, bukan multipart. Maksimal 3 foto, "
    f"{MAX_BYTES // 1024 // 1024} MB per foto. Hanya pelapor, dan hanya sebelum ditinjau.",
    openapi_extra={"requestBody": {"required": True, "content": BINARY}},
    responses=WRITE["responses"] | errors(413, 415),
)
def upload_photo(
    report_id: uuid.UUID, position: Position, user: StoreOrSales, db: Db, photo: UploadedPhoto
) -> StockReportOut:
    return service.save_photo(db, user, report_id, position, photo)


@router.get(
    "/{report_id}/photos/{position}",
    summary="Unduh foto lampiran (Supervisor 04)",
    response_class=Response,
    responses=READ["responses"] | {200: {"content": BINARY}},
)
def download_photo(report_id: uuid.UUID, position: Position, user: CurrentUser, db: Db) -> Response:
    photo = service.get_photo(db, user, report_id, position)
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-cache"}
    return Response(photo.content, media_type=photo.content_type, headers=headers)


@router.post(
    "/{report_id}/review",
    summary="Validasi atau minta perbaikan (Supervisor 04)",
    description="Validasi mengganti stok tercatat dengan hasil hitung. Setelah diminta "
    "perbaikan, pelapor mengirim laporan baru. Laporan yang dibuat sebelum mutasi stok "
    "terakhir dijawab `409 STALE_VERSION`.",
    **WRITE,
)
def review_stock_report(
    report_id: uuid.UUID, body: ReviewReportIn, user: SupervisorUser, db: Db
) -> StockReportOut:
    return service.review_report(db, user, report_id, body)
