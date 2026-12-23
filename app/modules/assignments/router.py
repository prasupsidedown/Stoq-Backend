import uuid
from datetime import date

from fastapi import APIRouter

from app.core.schemas import NOT_IMPLEMENTED, not_implemented
from app.core.security import CurrentUser, SalesUser, StoreUser, SupervisorUser
from app.modules.assignments.schemas import (
    AssignmentOut,
    AssignmentStatus,
    CountIn,
    FailIn,
    ReviewDiscrepancyIn,
    TaskType,
)

router = APIRouter(prefix="/assignments", tags=["Penugasan & pengiriman"])


@router.get(
    "",
    summary="Daftar tugas (Sales 02, Toko: Tracking Pengiriman)",
    description="Toko melihat tugas yang menuju atau mengambil dari tokonya, sales melihat "
    "tugasnya sendiri, supervisor melihat semua. `date` memakai zona waktu Asia/Jakarta.",
    **NOT_IMPLEMENTED,
)
def list_assignments(
    user: CurrentUser,
    status: AssignmentStatus | None = None,
    type: TaskType | None = None,
    date: date | None = None,
) -> list[AssignmentOut]:
    raise not_implemented()


@router.get("/{assignment_id}", summary="Detail tugas (Sales 05, 06)", **NOT_IMPLEMENTED)
def get_assignment(assignment_id: uuid.UUID, user: CurrentUser) -> AssignmentOut:
    raise not_implemented()


@router.post(
    "/{assignment_id}/ship",
    summary="Mulai antar: assigned ke shipped",
    description="Untuk delivery dan transfer. Barang pindah ke stok bawaan sales. "
    "Tanpa body: jumlah mengikuti penugasan. Panggilan ulang aman.",
    **NOT_IMPLEMENTED,
)
def ship_assignment(assignment_id: uuid.UUID, user: SalesUser) -> AssignmentOut:
    raise not_implemented()


@router.post(
    "/{assignment_id}/deliver",
    summary="Konfirmasi penyerahan di toko: shipped ke arrived (Sales 07a)",
    description="Stok toko belum bertambah sampai toko mengonfirmasi penerimaan.",
    **NOT_IMPLEMENTED,
)
def deliver_assignment(assignment_id: uuid.UUID, body: CountIn, user: SalesUser) -> AssignmentOut:
    raise not_implemented()


@router.post(
    "/{assignment_id}/pickup",
    summary="Konfirmasi pengambilan retur: assigned ke picked_up (Sales 07b)",
    description="Hanya untuk return_pickup. Stok toko berkurang sebesar jumlah yang diambil.",
    **NOT_IMPLEMENTED,
)
def pickup_return(assignment_id: uuid.UUID, body: CountIn, user: SalesUser) -> AssignmentOut:
    raise not_implemented()


@router.post(
    "/{assignment_id}/fail",
    summary="Laporkan tugas gagal",
    description="Agent menyusun rencana lanjutan yang tetap butuh persetujuan supervisor.",
    **NOT_IMPLEMENTED,
)
def fail_assignment(assignment_id: uuid.UUID, body: FailIn, user: SalesUser) -> AssignmentOut:
    raise not_implemented()


@router.post(
    "/{assignment_id}/receive",
    summary="Konfirmasi penerimaan oleh toko tujuan (Toko: Konfirmasi Penerimaan)",
    description="Stok toko bertambah sebesar jumlah yang diterima.",
    **NOT_IMPLEMENTED,
)
def receive_assignment(assignment_id: uuid.UUID, body: CountIn, user: StoreUser) -> AssignmentOut:
    raise not_implemented()


@router.post(
    "/{assignment_id}/review-discrepancy",
    summary="Catat review selisih penerimaan",
    description="Hanya mencatat review; stok tidak berubah.",
    **NOT_IMPLEMENTED,
)
def review_discrepancy(
    assignment_id: uuid.UUID, body: ReviewDiscrepancyIn, user: SupervisorUser
) -> AssignmentOut:
    raise not_implemented()
