import uuid

from fastapi import APIRouter, BackgroundTasks

from app.core.db import Db
from app.core.errors import error_response
from app.core.schemas import READ, WRITE
from app.core.security import SupervisorUser
from app.modules.agent import service as agent
from app.modules.proposals import service
from app.modules.proposals.schemas import (
    ApproveIn,
    DecisionIn,
    ProposalOut,
    ProposalPatchIn,
    ProposalStatus,
)

router = APIRouter(prefix="/proposals", tags=["Usulan & approval"])

STALE = "Bila `revision` bukan revisi terbaru, dijawab `409 STALE_VERSION`."


@router.get("", summary="Daftar rencana AI (Supervisor 05)", **READ)
def list_proposals(
    user: SupervisorUser, db: Db, status: ProposalStatus | None = None
) -> list[ProposalOut]:
    return service.list_proposals(db, user, status)


@router.get("/{proposal_id}", summary="Rincian kegiatan rencana (Supervisor 06)", **READ)
def get_proposal(proposal_id: uuid.UUID, user: SupervisorUser, db: Db) -> ProposalOut:
    return service.get_proposal(db, user, proposal_id)


@router.patch(
    "/{proposal_id}",
    summary="Edit jumlah, sales, atau jadwal tugas (Supervisor 07)",
    description="Membuat revisi baru yang tetap harus disetujui. Id tugas berubah di setiap "
    f"revisi. {STALE}",
    **WRITE,
)
def update_proposal(
    proposal_id: uuid.UUID, body: ProposalPatchIn, user: SupervisorUser, db: Db
) -> ProposalOut:
    return service.update_proposal(db, user, proposal_id, body)


@router.post(
    "/{proposal_id}/approve",
    summary="Setujui dan eksekusi (Supervisor 07)",
    description="Bila stok berubah, dijawab `409 INSUFFICIENT_STOCK` dan usulan menjadi "
    "needs_revision. Perubahan lain, misalnya kebutuhan toko, dijawab `409 PROPOSAL_OUTDATED`, "
    f"`INVALID_SALES`, atau `INVALID_SCHEDULE`. Panggilan ulang aman. {STALE}",
    **WRITE,
)
def approve_proposal(
    proposal_id: uuid.UUID, body: ApproveIn, user: SupervisorUser, db: Db
) -> ProposalOut:
    proposal, problems = service.approve_proposal(db, user, proposal_id, body.revision)
    if problems:
        # Dikembalikan, bukan di-raise, supaya status needs_revision tetap tersimpan.
        code, message = problems[0]
        return error_response(409, code, message, [m for _, m in problems])
    return proposal


@router.post(
    "/{proposal_id}/reject",
    summary="Tolak rencana (Supervisor 07)",
    description=f"Request toko tetap terbuka untuk direncanakan ulang. {STALE}",
    **WRITE,
)
def reject_proposal(
    proposal_id: uuid.UUID, body: DecisionIn, user: SupervisorUser, db: Db
) -> ProposalOut:
    return service.reject_proposal(db, user, proposal_id, body.revision, body.note)


@router.post(
    "/{proposal_id}/request-revision",
    summary="Minta AI susun ulang (Supervisor 07)",
    description="Agent membuat revisi baru berdasarkan `note` di latar belakang. Rencana berstatus "
    "needs_revision sampai revisi baru siap; pantau lewat GET /proposals/{id}. "
    f"{STALE}",
    **WRITE,
)
def request_revision(
    proposal_id: uuid.UUID,
    body: DecisionIn,
    user: SupervisorUser,
    db: Db,
    background: BackgroundTasks,
) -> ProposalOut:
    proposal = service.request_revision(db, user, proposal_id, body.revision, body.note)
    agent.enqueue(db, background, user, proposal.route_id, "revision")
    return service.build_proposals(db, [proposal])[0]
