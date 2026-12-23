import uuid

from fastapi import APIRouter

from app.core.schemas import NOT_IMPLEMENTED, not_implemented
from app.core.security import CurrentUser, SalesUser, StoreUser, SupervisorUser
from app.modules.assignments.schemas import (
    AssignmentOut,
    AssignmentStatus,
    FailDeliveryIn,
    ReceiveIn,
    ReviewDiscrepancyIn,
)

router = APIRouter(prefix="/assignments", tags=["Penugasan & pengiriman"])


@router.get("", summary="Daftar tugas/pengiriman sesuai role (S04, S05, S08)", **NOT_IMPLEMENTED)
def list_assignments(
    user: CurrentUser, status: AssignmentStatus | None = None
) -> list[AssignmentOut]:
    raise not_implemented()


@router.get("/{assignment_id}", summary="Detail tugas (S06)", **NOT_IMPLEMENTED)
def get_assignment(assignment_id: uuid.UUID, user: CurrentUser) -> AssignmentOut:
    raise not_implemented()


@router.post(
    "/{assignment_id}/ship",
    summary="Tandai dikirim (S06)",
    description="Tanpa body: jumlah mengikuti penugasan. Panggilan ulang aman.",
    **NOT_IMPLEMENTED,
)
def ship_assignment(assignment_id: uuid.UUID, user: SalesUser) -> AssignmentOut:
    raise not_implemented()


@router.post(
    "/{assignment_id}/fail",
    summary="Laporkan gagal kirim (S06)",
    description="Agent menyusun rencana lanjutan yang tetap butuh persetujuan supervisor.",
    **NOT_IMPLEMENTED,
)
def fail_assignment(
    assignment_id: uuid.UUID, body: FailDeliveryIn, user: SalesUser
) -> AssignmentOut:
    raise not_implemented()


@router.post("/{assignment_id}/receive", summary="Konfirmasi penerimaan (S04)", **NOT_IMPLEMENTED)
def receive_assignment(assignment_id: uuid.UUID, body: ReceiveIn, user: StoreUser) -> AssignmentOut:
    raise not_implemented()


@router.post(
    "/{assignment_id}/review-discrepancy",
    summary="Catat review selisih penerimaan (S09)",
    description="Hanya mencatat review; stok tidak berubah.",
    **NOT_IMPLEMENTED,
)
def review_discrepancy(
    assignment_id: uuid.UUID, body: ReviewDiscrepancyIn, user: SupervisorUser
) -> AssignmentOut:
    raise not_implemented()
