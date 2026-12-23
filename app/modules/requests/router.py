import uuid

from fastapi import APIRouter

from app.core.schemas import NOT_IMPLEMENTED, IdempotencyKey, not_implemented
from app.core.security import StoreOrSupervisor, StoreUser, SupervisorUser
from app.modules.requests.schemas import RejectRequestIn, RequestIn, RequestOut, RequestStatus

router = APIRouter(prefix="/requests", tags=["Request barang"])


@router.get("", summary="Daftar request (S03, S08)", **NOT_IMPLEMENTED)
def list_requests(
    user: StoreOrSupervisor,
    store_id: uuid.UUID | None = None,
    status: RequestStatus | None = None,
) -> list[RequestOut]:
    raise not_implemented()


@router.post("", summary="Kirim request barang (S03)", status_code=201, **NOT_IMPLEMENTED)
def create_request(body: RequestIn, user: StoreUser, idempotency_key: IdempotencyKey) -> RequestOut:
    raise not_implemented()


@router.post("/{request_id}/reject", summary="Tolak request secara eksplisit", **NOT_IMPLEMENTED)
def reject_request(
    request_id: uuid.UUID, body: RejectRequestIn, user: SupervisorUser
) -> RequestOut:
    raise not_implemented()
