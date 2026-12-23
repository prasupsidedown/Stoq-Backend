import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import Select, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.errors import AppError, not_found
from app.models import StockRequest, StockRequestItem, Store, User
from app.modules.auth.schemas import StoreRef
from app.modules.requests.schemas import RequestIn, RequestItemOut, RequestOut, RequestStatus
from app.modules.stores.schemas import ProductRef
from app.modules.stores.service import accessible_stores, get_own_store, get_store_stock


@dataclass(frozen=True)
class Allocation:
    allocated: int
    received: int
    assignment_status: str


# Penugasan gagal kirim tidak dihitung, jadi kebutuhannya terbuka lagi.
# Bila satu pengiriman melayani beberapa request dan yang diterima kurang,
# jumlah diterima dibagikan ke request terlama lebih dulu.
ALLOCATIONS = text("""
    select * from (
      select ra.request_item_id, ra.allocated_qty, a.status,
        greatest(0, least(ra.allocated_qty, coalesce(ai.received_qty, 0) - coalesce(
          sum(ra.allocated_qty) over (
            partition by ra.assignment_item_id order by r.created_at, ra.request_item_id
            rows between unbounded preceding and 1 preceding
          ), 0))) as received_qty
      from request_allocations ra
      join request_items ri on ri.id = ra.request_item_id
      join requests r on r.id = ri.request_id
      join assignment_items ai on ai.id = ra.assignment_item_id
      join assignments a on a.id = ai.assignment_id
      where a.status <> 'failed' and ra.assignment_item_id in (
        select assignment_item_id from request_allocations where request_item_id = any(:items)
      )
    ) t where request_item_id = any(:items)
""")

# Kontrak dengan modul agent: snapshot revisi menyimpan "request_ids" yang direncanakan.
PLANNED = text("""
    select distinct ref::uuid
    from proposals p
    join proposal_revisions pr on pr.proposal_id = p.id and pr.revision = p.revision
    cross join lateral jsonb_array_elements_text(
      coalesce(pr.snapshot -> 'request_ids', '[]')) as ref
    where p.store_id = any(:stores)
      and p.status in ('pending_approval', 'approved', 'needs_revision')
""")


def derive_status(rejected: bool, planned: bool, assignment_statuses: set[str]) -> RequestStatus:
    """Status request dihitung dari kejadian backend, tidak pernah disimpan atau diedit."""
    if rejected:
        return "rejected"
    if "assigned" in assignment_statuses:
        return "approved"
    if "shipped" in assignment_statuses:
        return "shipped"
    if assignment_statuses:
        return "received"
    return "planned" if planned else "submitted"


def build_requests(db: Session, requests: Sequence[StockRequest]) -> list[RequestOut]:
    if not requests:
        return []
    item_ids = [item.id for request in requests for item in request.items]
    allocations: dict[uuid.UUID, list[Allocation]] = defaultdict(list)
    for item_id, allocated, status, received in db.execute(ALLOCATIONS, {"items": item_ids}):
        allocations[item_id].append(Allocation(allocated, received, status))
    store_ids = list({request.store_id for request in requests})
    planned = set(db.scalars(PLANNED, {"stores": store_ids}))

    result = []
    for request in requests:
        items = [
            RequestItemOut(
                product=ProductRef.model_validate(item.product),
                requested_qty=item.requested_qty,
                allocated_qty=sum(a.allocated for a in allocations[item.id]),
                received_qty=sum(a.received for a in allocations[item.id]),
            )
            for item in sorted(request.items, key=lambda item: item.product.name)
        ]
        allocated = sum(item.allocated_qty for item in items)
        statuses = {a.assignment_status for i in request.items for a in allocations[i.id]}
        result.append(
            RequestOut(
                id=request.id,
                store=StoreRef.model_validate(request.store),
                status=derive_status(
                    request.rejected_at is not None, request.id in planned, statuses
                ),
                is_partial=0 < allocated < sum(item.requested_qty for item in items),
                note=request.note,
                rejection_reason=request.rejection_reason,
                items=items,
                created_at=request.created_at,
            )
        )
    return result


def _query() -> Select[tuple[StockRequest]]:
    return select(StockRequest).options(
        joinedload(StockRequest.store),
        selectinload(StockRequest.items).joinedload(StockRequestItem.product),
    )


def list_requests(
    db: Session, user: User, store_id: uuid.UUID | None, status: RequestStatus | None
) -> list[RequestOut]:
    stores = accessible_stores(user).with_only_columns(Store.id)
    query = _query().where(StockRequest.store_id.in_(stores))
    if store_id:
        query = query.where(StockRequest.store_id == store_id)
    requests = db.scalars(query.order_by(StockRequest.created_at.desc(), StockRequest.id)).all()
    return [r for r in build_requests(db, requests) if status is None or r.status == status]


def create_request(db: Session, user: User, body: RequestIn, key: uuid.UUID) -> RequestOut:
    store = get_own_store(db, user)
    wanted = {item.product_id: item.qty for item in body.items}
    get_store_stock(db, store.id, wanted)

    # Request paralel dengan key sama menunggu di sini sampai transaksi pertama selesai.
    request_id = db.scalar(
        insert(StockRequest)
        .values(
            id=uuid.uuid4(),
            store_id=store.id,
            created_by=user.id,
            note=body.note,
            idempotency_key=key,
        )
        .on_conflict_do_nothing(index_elements=["created_by", "idempotency_key"])
        .returning(StockRequest.id)
    )
    if request_id:
        db.execute(
            insert(StockRequestItem),
            [
                {"request_id": request_id, "product_id": product_id, "requested_qty": qty}
                for product_id, qty in wanted.items()
            ],
        )
    request = db.scalars(
        _query().where(StockRequest.created_by == user.id, StockRequest.idempotency_key == key)
    ).one()
    stored = {item.product_id: item.requested_qty for item in request.items}
    if stored != wanted or request.note != body.note:
        raise AppError(
            409, "IDEMPOTENCY_KEY_REUSED", "Idempotency-Key sudah dipakai untuk isi yang berbeda."
        )
    return build_requests(db, [request])[0]


def reject_request(db: Session, user: User, request_id: uuid.UUID, reason: str) -> RequestOut:
    stores = accessible_stores(user).with_only_columns(Store.id)
    locked = db.scalar(
        select(StockRequest.id)
        .where(StockRequest.id == request_id, StockRequest.store_id.in_(stores))
        .with_for_update()
    )
    if locked is None:
        raise not_found("Request tidak ditemukan.")
    request = db.scalars(_query().where(StockRequest.id == request_id)).one()
    current = build_requests(db, [request])[0]
    if current.status not in {"submitted", "planned"}:
        raise AppError(
            409,
            "REQUEST_ALREADY_PROCESSED",
            "Request sudah ditolak atau sudah diproses menjadi pengiriman.",
            {"status": current.status},
        )
    request.rejected_by = user.id
    request.rejected_at = func.now()
    request.rejection_reason = reason
    db.execute(
        text("""
            insert into audit_logs (organization_id, entity_type, entity_id, event_type,
                                    actor_type, actor_id, details)
            values (:org, 'request', :id, 'rejected', 'user', :actor,
                    jsonb_build_object('reason', cast(:reason as text)))
        """),
        {"org": user.organization_id, "id": request_id, "actor": user.id, "reason": reason},
    )
    db.flush()
    return build_requests(db, [request])[0]
