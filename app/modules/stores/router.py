import uuid

from fastapi import APIRouter

from app.core.db import Db
from app.core.schemas import READ
from app.core.security import CurrentUser, SupervisorUser
from app.models import Store
from app.modules.stores import service
from app.modules.stores.schemas import EligibleSalesOut, StoreInventoryOut, StoreOut

router = APIRouter(prefix="/stores", tags=["Toko & stok"])


@router.get("", summary="Daftar toko yang boleh diakses", **READ)
def list_stores(user: CurrentUser, db: Db) -> list[StoreOut]:
    stores = db.scalars(service.accessible_stores(user).order_by(Store.name))
    return [StoreOut.model_validate(store) for store in stores]


@router.get("/{store_id}/inventory", summary="Stok satu toko (Toko: Daftar Stok)", **READ)
def get_store_inventory(store_id: uuid.UUID, user: CurrentUser, db: Db) -> StoreInventoryOut:
    store = service.get_store(db, user, store_id)
    return service.build_inventories(db, [store])[0]


@router.get(
    "/{store_id}/sales", summary="Pilihan sales saat mengedit rencana (Supervisor 07)", **READ
)
def list_eligible_sales(
    store_id: uuid.UUID, user: SupervisorUser, db: Db
) -> list[EligibleSalesOut]:
    return service.list_eligible_sales(db, service.get_store(db, user, store_id))
