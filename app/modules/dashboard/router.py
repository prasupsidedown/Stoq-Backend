from fastapi import APIRouter

from app.core.schemas import NOT_IMPLEMENTED, not_implemented
from app.core.security import SupervisorUser
from app.modules.dashboard.schemas import DashboardOut, SalesMonitoringOut, StockMonitoringOut

router = APIRouter(prefix="/supervisor", tags=["Dashboard supervisor"])


@router.get("/dashboard", summary="Dashboard operasional (Supervisor 01)", **NOT_IMPLEMENTED)
def get_dashboard(user: SupervisorUser) -> DashboardOut:
    raise not_implemented()


@router.get("/stock", summary="Monitoring stok per lokasi (Supervisor 02)", **NOT_IMPLEMENTED)
def get_stock_monitoring(user: SupervisorUser) -> StockMonitoringOut:
    raise not_implemented()


@router.get("/sales", summary="Monitoring sales (Supervisor 03)", **NOT_IMPLEMENTED)
def get_sales_monitoring(user: SupervisorUser) -> SalesMonitoringOut:
    raise not_implemented()
