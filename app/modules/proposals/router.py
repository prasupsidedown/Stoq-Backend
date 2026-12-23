import uuid

from fastapi import APIRouter

from app.core.schemas import NOT_IMPLEMENTED, not_implemented
from app.core.security import SupervisorUser
from app.modules.proposals.schemas import (
    ApproveIn,
    DecisionIn,
    ProposalOut,
    ProposalPatchIn,
    ProposalStatus,
)

router = APIRouter(prefix="/proposals", tags=["Usulan & approval"])

STALE = "Bila `revision` bukan revisi terbaru, dijawab `409 STALE_VERSION`."


@router.get("", summary="Daftar rencana AI (Supervisor 05)", **NOT_IMPLEMENTED)
def list_proposals(user: SupervisorUser, status: ProposalStatus | None = None) -> list[ProposalOut]:
    raise not_implemented()


@router.get("/{proposal_id}", summary="Rincian kegiatan rencana (Supervisor 06)", **NOT_IMPLEMENTED)
def get_proposal(proposal_id: uuid.UUID, user: SupervisorUser) -> ProposalOut:
    raise not_implemented()


@router.patch(
    "/{proposal_id}",
    summary="Edit jumlah, sales, atau jadwal tugas (Supervisor 07)",
    description=f"Membuat revisi baru yang tetap harus disetujui. {STALE}",
    **NOT_IMPLEMENTED,
)
def update_proposal(
    proposal_id: uuid.UUID, body: ProposalPatchIn, user: SupervisorUser
) -> ProposalOut:
    raise not_implemented()


@router.post(
    "/{proposal_id}/approve",
    summary="Setujui dan eksekusi (Supervisor 07)",
    description="Bila stok berubah, dijawab `409 INSUFFICIENT_STOCK` dan usulan menjadi "
    f"needs_revision. {STALE}",
    **NOT_IMPLEMENTED,
)
def approve_proposal(proposal_id: uuid.UUID, body: ApproveIn, user: SupervisorUser) -> ProposalOut:
    raise not_implemented()


@router.post(
    "/{proposal_id}/reject",
    summary="Tolak rencana (Supervisor 07)",
    description=f"Request toko tetap terbuka untuk direncanakan ulang. {STALE}",
    **NOT_IMPLEMENTED,
)
def reject_proposal(proposal_id: uuid.UUID, body: DecisionIn, user: SupervisorUser) -> ProposalOut:
    raise not_implemented()


@router.post(
    "/{proposal_id}/request-revision",
    summary="Minta AI susun ulang (Supervisor 07)",
    description=f"Agent membuat revisi baru berdasarkan `note`. {STALE}",
    **NOT_IMPLEMENTED,
)
def request_revision(proposal_id: uuid.UUID, body: DecisionIn, user: SupervisorUser) -> ProposalOut:
    raise not_implemented()
