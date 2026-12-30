import uuid

from fastapi import APIRouter

from app.core.db import Db
from app.core.schemas import READ, WRITE, IdempotencyKey
from app.core.security import SalesOrSupervisor, SalesUser
from app.modules.visits import service
from app.modules.visits.schemas import VisitIn, VisitOut

router = APIRouter(prefix="/visits", tags=["Kunjungan toko"])


@router.get(
    "",
    summary="Daftar kunjungan, terbaru lebih dulu",
    description="Sales melihat kunjungannya sendiri, supervisor melihat semua.",
    **READ,
)
def list_visits(
    user: SalesOrSupervisor, db: Db, store_id: uuid.UUID | None = None
) -> list[VisitOut]:
    return service.list_visits(db, user, store_id)


@router.post("", summary="Catat kunjungan (Sales 04)", status_code=201, **WRITE)
def create_visit(
    body: VisitIn, user: SalesUser, db: Db, idempotency_key: IdempotencyKey
) -> VisitOut:
    return service.create_visit(db, user, body, idempotency_key)
