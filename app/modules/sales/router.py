from fastapi import APIRouter

from app.core.db import Db
from app.core.schemas import NOT_IMPLEMENTED, READ, not_implemented
from app.core.security import SalesUser
from app.modules.sales import service
from app.modules.sales.schemas import CarriedStockOut, SalesDashboardOut

router = APIRouter(prefix="/sales/me", tags=["Beranda & stok bawaan sales"])


@router.get("/dashboard", summary="Ringkasan tugas hari ini (Sales 01)", **NOT_IMPLEMENTED)
def get_dashboard(user: SalesUser) -> SalesDashboardOut:
    raise not_implemented()


@router.get("/inventory", summary="Stok yang sedang dibawa (Sales 03)", **READ)
def get_carried_stock(user: SalesUser, db: Db) -> CarriedStockOut:
    return service.carried_stock(db, user)
