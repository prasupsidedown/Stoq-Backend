from fastapi import APIRouter

from app.core.schemas import NOT_IMPLEMENTED, not_implemented
from app.core.security import SupervisorUser
from app.modules.agent.schemas import AgentRunOut, RunIn

router = APIRouter(prefix="/agent/runs", tags=["AI agent"])


@router.get("", summary="Aktivitas agent (S10)", **NOT_IMPLEMENTED)
def list_runs(user: SupervisorUser) -> list[AgentRunOut]:
    raise not_implemented()


@router.post(
    "",
    summary="Jalankan analisis manual atau ulangi (S10)",
    status_code=202,
    description="Analisis berjalan di latar belakang; pantau lewat GET /agent/runs.",
    **NOT_IMPLEMENTED,
)
def create_run(body: RunIn, user: SupervisorUser) -> AgentRunOut:
    raise not_implemented()
