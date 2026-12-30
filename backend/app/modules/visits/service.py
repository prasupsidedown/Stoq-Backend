import uuid

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload

from app.core.audit import log_event
from app.core.errors import idempotency_key_reused
from app.models import Store, StoreVisit, User
from app.modules.stores.service import accessible_stores, get_store
from app.modules.visits.schemas import VisitIn, VisitOut


def _query() -> Select[tuple[StoreVisit]]:
    return select(StoreVisit).options(joinedload(StoreVisit.store), joinedload(StoreVisit.sales))


def list_visits(db: Session, user: User, store_id: uuid.UUID | None) -> list[VisitOut]:
    if user.role == "sales":
        query = _query().where(StoreVisit.sales_id == user.id)
    else:
        stores = accessible_stores(user).with_only_columns(Store.id)
        query = _query().where(StoreVisit.store_id.in_(stores))
    if store_id:
        query = query.where(StoreVisit.store_id == store_id)
    visits = db.scalars(query.order_by(StoreVisit.visited_at.desc(), StoreVisit.id))
    return [VisitOut.model_validate(visit) for visit in visits]


def create_visit(db: Session, user: User, body: VisitIn, key: uuid.UUID) -> VisitOut:
    store = get_store(db, user, body.store_id)
    created = db.scalar(
        insert(StoreVisit)
        .values(id=uuid.uuid4(), sales_id=user.id, idempotency_key=key, **body.model_dump())
        .on_conflict_do_nothing(index_elements=["sales_id", "idempotency_key"])
        .returning(StoreVisit.id)
    )
    visit = db.scalars(
        _query().where(StoreVisit.sales_id == user.id, StoreVisit.idempotency_key == key)
    ).one()
    if any(getattr(visit, name) != value for name, value in body.model_dump().items()):
        raise idempotency_key_reused()
    if created:
        log_event(
            db,
            user,
            visit,
            "recorded",
            title="Kunjungan toko",
            description=f"{store.name} · {visit.result}",
        )
    return VisitOut.model_validate(visit)
