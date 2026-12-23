import uuid

from fastapi import APIRouter, BackgroundTasks

from app.core.db import Db
from app.core.schemas import READ, WRITE, IdempotencyKey
from app.core.security import StoreOrSupervisor, StoreUser, SupervisorUser
from app.modules.agent import service as agent
from app.modules.requests import service
from app.modules.requests.schemas import RejectRequestIn, RequestIn, RequestOut, RequestStatus

router = APIRouter(prefix="/requests", tags=["Request barang"])


@router.get("", summary="Daftar request, terbaru lebih dulu (Toko: Daftar Request)", **READ)
def list_requests(
    user: StoreOrSupervisor,
    db: Db,
    store_id: uuid.UUID | None = None,
    status: RequestStatus | None = None,
) -> list[RequestOut]:
    return service.list_requests(db, user, store_id, status)


@router.post("", summary="Kirim request barang (Toko: Request Barang)", status_code=201, **WRITE)
def create_request(
    body: RequestIn,
    user: StoreUser,
    db: Db,
    idempotency_key: IdempotencyKey,
    background: BackgroundTasks,
) -> RequestOut:
    request = service.create_request(db, user, body, idempotency_key)
    agent.auto_run(db, background, user, request.store.id, "request")
    return request


@router.post(
    "/{request_id}/reject",
    summary="Tolak request secara eksplisit",
    description="Hanya untuk status submitted atau planned; selain itu dijawab "
    "`409 REQUEST_ALREADY_PROCESSED`.",
    **WRITE,
)
def reject_request(
    request_id: uuid.UUID, body: RejectRequestIn, user: SupervisorUser, db: Db
) -> RequestOut:
    return service.reject_request(db, user, request_id, body.reason)
