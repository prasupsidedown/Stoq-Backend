import uuid

from fastapi import APIRouter

from app.core.db import Db
from app.core.schemas import READ, WRITE, IdempotencyKey
from app.core.security import StoreOrSupervisor, StoreUser
from app.modules.returns import service
from app.modules.returns.schemas import ReturnIn, ReturnOut, ReturnStatus

router = APIRouter(prefix="/returns", tags=["Retur barang"])


@router.get("", summary="Daftar retur, terbaru lebih dulu (Toko: Riwayat Transaksi)", **READ)
def list_returns(
    user: StoreOrSupervisor,
    db: Db,
    store_id: uuid.UUID | None = None,
    status: ReturnStatus | None = None,
) -> list[ReturnOut]:
    return service.list_returns(db, user, store_id, status)


@router.post(
    "",
    summary="Ajukan retur (Toko: Retur Barang)",
    status_code=201,
    description="Stok toko belum berkurang sampai barang dijemput sales. Jumlah yang melebihi "
    "stok dijawab `422 RETURN_EXCEEDS_STOCK`.",
    **WRITE,
)
def create_return(
    body: ReturnIn, user: StoreUser, db: Db, idempotency_key: IdempotencyKey
) -> ReturnOut:
    return service.create_return(db, user, body, idempotency_key)
