from fastapi import APIRouter

from app.core.db import Db
from app.core.schemas import READ
from app.core.security import SupervisorUser
from app.modules.dashboard import service
from app.modules.dashboard.schemas import DashboardOut, SalesMonitoringOut, StockMonitoringOut

router = APIRouter(prefix="/supervisor", tags=["Dashboard supervisor"])


@router.get("/dashboard", summary="Dashboard operasional (Supervisor 01)", **READ)
def get_dashboard(user: SupervisorUser, db: Db) -> DashboardOut:
    return service.dashboard(db, user)


@router.get("/stock", summary="Monitoring stok per lokasi (Supervisor 02)", **READ)
def get_stock_monitoring(user: SupervisorUser, db: Db) -> StockMonitoringOut:
    return service.stock_monitoring(db, user)


@router.get("/sales", summary="Monitoring sales (Supervisor 03)", **READ)
def get_sales_monitoring(user: SupervisorUser, db: Db) -> SalesMonitoringOut:
    return service.sales_monitoring(db, user)
