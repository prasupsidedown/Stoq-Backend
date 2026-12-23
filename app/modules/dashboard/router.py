from fastapi import APIRouter

from app.core.schemas import NOT_IMPLEMENTED, not_implemented
from app.core.security import SupervisorUser
from app.modules.dashboard.schemas import DashboardOut

router = APIRouter(prefix="/supervisor", tags=["Dashboard supervisor"])


@router.get("/dashboard", summary="Ringkasan dan monitoring stok (S08)", **NOT_IMPLEMENTED)
def get_dashboard(user: SupervisorUser) -> DashboardOut:
    raise not_implemented()
