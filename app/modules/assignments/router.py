import uuid
from datetime import date

from fastapi import APIRouter, BackgroundTasks

from app.core.db import Db
from app.core.schemas import READ, WRITE
from app.core.security import CurrentUser, SalesUser, StoreUser, SupervisorUser
from app.modules.agent import service as agent
from app.modules.assignments import service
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
    **READ,
)
def list_assignments(
    user: CurrentUser,
    db: Db,
    status: AssignmentStatus | None = None,
    type: TaskType | None = None,
    date: date | None = None,
) -> list[AssignmentOut]:
    return service.list_assignments(db, user, status, type, date)


@router.get("/{assignment_id}", summary="Detail tugas (Sales 05, 06)", **READ)
def get_assignment(assignment_id: uuid.UUID, user: CurrentUser, db: Db) -> AssignmentOut:
    return service.get_assignment(db, user, assignment_id)


@router.post(
    "/{assignment_id}/ship",
    summary="Mulai antar: assigned ke shipped",
    description="Untuk delivery dan transfer. Barang pindah ke stok bawaan sales. "
    "Tanpa body: jumlah mengikuti penugasan. Panggilan ulang aman.",
    **WRITE,
)
def ship_assignment(assignment_id: uuid.UUID, user: SalesUser, db: Db) -> AssignmentOut:
    return service.ship(db, user, assignment_id)


@router.post(
    "/{assignment_id}/deliver",
    summary="Konfirmasi penyerahan di toko: shipped ke arrived (Sales 07a)",
    description="Stok toko belum bertambah sampai toko mengonfirmasi penerimaan.",
    **WRITE,
)
def deliver_assignment(
    assignment_id: uuid.UUID, body: CountIn, user: SalesUser, db: Db
) -> AssignmentOut:
    return service.deliver(db, user, assignment_id, body)


@router.post(
    "/{assignment_id}/pickup",
    summary="Konfirmasi pengambilan retur: assigned ke picked_up (Sales 07b)",
    description="Hanya untuk return_pickup. Stok toko berkurang sebesar jumlah yang diambil.",
    **WRITE,
)
def pickup_return(
    assignment_id: uuid.UUID, body: CountIn, user: SalesUser, db: Db
) -> AssignmentOut:
    return service.pickup(db, user, assignment_id, body)


@router.post(
    "/{assignment_id}/fail",
    summary="Laporkan tugas gagal",
    description="Untuk tugas yang belum diserahkan. Reservasi gudang dilepas; barang yang sudah "
    "diantar tetap tercatat dibawa sales. Agent menyusun rencana lanjutan di latar belakang yang "
    "tetap butuh persetujuan supervisor.",
    **WRITE,
)
def fail_assignment(
    assignment_id: uuid.UUID, body: FailIn, user: SalesUser, db: Db, background: BackgroundTasks
) -> AssignmentOut:
    assignment, route_id = service.fail(db, user, assignment_id, body.reason)
    if route_id:
        agent.enqueue(db, background, user, route_id, "delivery_failed")
    return assignment


@router.post(
    "/{assignment_id}/receive",
    summary="Konfirmasi penerimaan oleh toko tujuan (Toko: Konfirmasi Penerimaan)",
    description="Setelah sales mencatat penyerahan. Stok toko bertambah sebesar jumlah yang "
    "diterima; kekurangannya tetap tercatat dibawa sales dan ditinjau supervisor.",
    **WRITE,
)
def receive_assignment(
    assignment_id: uuid.UUID, body: CountIn, user: StoreUser, db: Db
) -> AssignmentOut:
    return service.receive(db, user, assignment_id, body)


@router.post(
    "/{assignment_id}/review-discrepancy",
    summary="Catat review selisih penerimaan",
    description="Hanya mencatat review; stok tidak berubah.",
    **WRITE,
)
def review_discrepancy(
    assignment_id: uuid.UUID, body: ReviewDiscrepancyIn, user: SupervisorUser, db: Db
) -> AssignmentOut:
    return service.review_discrepancy(db, user, assignment_id, body.note)
