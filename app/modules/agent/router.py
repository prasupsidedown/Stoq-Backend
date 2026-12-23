from fastapi import APIRouter, BackgroundTasks

from app.core.db import Db
from app.core.schemas import READ, WRITE
from app.core.security import SupervisorUser
from app.modules.agent import service
from app.modules.agent.schemas import AgentRunOut, RunIn

router = APIRouter(prefix="/agent/runs", tags=["AI agent"])


@router.get("", summary="Hasil analisis agent, terbaru lebih dulu (Supervisor 05)", **READ)
def list_runs(user: SupervisorUser, db: Db) -> list[AgentRunOut]:
    return service.list_runs(db, user)


@router.post(
    "",
    summary="Jalankan analisis manual atau ulangi (Supervisor 05)",
    status_code=202,
    description="Analisis berjalan di latar belakang; pantau lewat GET /agent/runs. Bila analisis "
    "yang sama masih berjalan, yang dikembalikan adalah analisis itu.",
    **WRITE,
)
def create_run(
    body: RunIn, user: SupervisorUser, db: Db, background: BackgroundTasks
) -> AgentRunOut:
    return service.enqueue(db, background, user, body.route_id, "manual")
