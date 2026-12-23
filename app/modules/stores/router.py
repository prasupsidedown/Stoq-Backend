import uuid

from fastapi import APIRouter

from app.core.schemas import NOT_IMPLEMENTED, not_implemented
from app.core.security import CurrentUser, SupervisorUser
from app.modules.stores.schemas import EligibleSalesOut, StoreInventoryOut, StoreOut

router = APIRouter(prefix="/stores", tags=["Toko & stok"])


@router.get("", summary="Daftar toko yang boleh diakses (S07, S08)", **NOT_IMPLEMENTED)
def list_stores(user: CurrentUser) -> list[StoreOut]:
    raise not_implemented()


@router.get("/{store_id}/inventory", summary="Stok satu toko (S02, S07, S08)", **NOT_IMPLEMENTED)
def get_store_inventory(store_id: uuid.UUID, user: CurrentUser) -> StoreInventoryOut:
    raise not_implemented()


@router.get(
    "/{store_id}/sales", summary="Pilihan sales saat mengedit usulan (S10)", **NOT_IMPLEMENTED
)
def list_eligible_sales(store_id: uuid.UUID, user: SupervisorUser) -> list[EligibleSalesOut]:
    raise not_implemented()
