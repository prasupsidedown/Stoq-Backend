import uuid
from collections.abc import Sequence

from sqlalchemy import Select, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload

from app.core.audit import log_event
from app.core.errors import AppError, idempotency_key_reused
from app.models import StockReturn, Store, StoreInventory, User
from app.modules.returns.schemas import ReturnIn, ReturnOut, ReturnStatus
from app.modules.stores.service import accessible_stores, get_own_store, get_store_stock

PLANNED = text("""
    select t.return_id
    from proposals p
    join proposal_tasks t on t.proposal_id = p.id and t.revision = p.revision
    where t.return_id = any(:returns)
      and p.status in ('pending_approval', 'approved', 'needs_revision')
""")
# Penjemputan yang gagal tidak dihitung, jadi retur bisa direncanakan ulang.
PICKUPS = text("""
    select return_id, status from assignments
    where return_id = any(:returns) and status <> 'failed'
""")
# Retur yang belum dijemput masih tercatat di stok toko.
OPEN_QTY = text("""
    select coalesce(sum(qty), 0) from returns r
    where store_id = :store and product_id = :product and not exists (
      select from assignments a where a.return_id = r.id and a.status = 'picked_up')
""")
DELIVERED_QTY = text("""
    select ai.received_qty - (
      select coalesce(sum(qty), 0) from returns
      where assignment_id = a.id and product_id = ai.product_id)
    from assignments a join assignment_items ai on ai.assignment_id = a.id
    where a.id = :assignment and ai.product_id = :product and a.destination_store_id = :store
      and a.status in ('received', 'received_with_discrepancy')
""")


def _query() -> Select[tuple[StockReturn]]:
    return select(StockReturn).options(
        joinedload(StockReturn.store), joinedload(StockReturn.product)
    )


def build_returns(db: Session, returns: Sequence[StockReturn]) -> list[ReturnOut]:
    params = {"returns": [row.id for row in returns]}
    planned = set(db.scalars(PLANNED, params))
    pickups = {return_id: status for return_id, status in db.execute(PICKUPS, params)}

    def status(row: StockReturn) -> ReturnStatus:
        if row.id in pickups:
            return "picked_up" if pickups[row.id] == "picked_up" else "scheduled"
        return "planned" if row.id in planned else "submitted"

    fields = set(ReturnOut.model_fields) - {"status"}
    return [
        ReturnOut.model_validate(
            {name: getattr(row, name) for name in fields} | {"status": status(row)}
        )
        for row in returns
    ]


def list_returns(
    db: Session, user: User, store_id: uuid.UUID | None, status: ReturnStatus | None
) -> list[ReturnOut]:
    stores = accessible_stores(user).with_only_columns(Store.id)
    query = _query().where(StockReturn.store_id.in_(stores))
    if store_id:
        query = query.where(StockReturn.store_id == store_id)
    rows = db.scalars(query.order_by(StockReturn.created_at.desc(), StockReturn.id)).all()
    return [row for row in build_returns(db, rows) if status is None or row.status == status]


def _check_quantity(db: Session, stock: StoreInventory, body: ReturnIn) -> None:
    params = {"store": stock.store_id, "product": stock.product_id}
    available = stock.recorded_qty - db.scalar(OPEN_QTY, params)
    if body.assignment_id:
        delivered = db.scalar(DELIVERED_QTY, params | {"assignment": body.assignment_id})
        if delivered is None:
            raise AppError(
                422,
                "INVALID_DELIVERY",
                "Pengiriman asal tidak ditemukan atau belum diterima untuk produk ini.",
            )
        available = min(available, delivered)
    if body.qty > available:
        raise AppError(
            422,
            "RETURN_EXCEEDS_STOCK",
            "Jumlah retur melebihi stok yang bisa dikembalikan.",
            {"available_qty": max(available, 0)},
        )


def create_return(db: Session, user: User, body: ReturnIn, key: uuid.UUID) -> ReturnOut:
    """Catat pengajuan saja. Stok toko baru berkurang saat barang dijemput sales."""
    store = get_own_store(db, user)
    stock = get_store_stock(db, store.id, [body.product_id])[body.product_id]
    # Kunci stok supaya pengajuan paralel tidak melebihi jumlah yang tersedia.
    db.refresh(stock, with_for_update={"of": StoreInventory})

    query = _query().where(StockReturn.created_by == user.id, StockReturn.idempotency_key == key)
    row = db.scalar(query)
    if row is None:
        _check_quantity(db, stock, body)
        created = db.scalar(
            insert(StockReturn)
            .values(
                id=uuid.uuid4(),
                store_id=store.id,
                created_by=user.id,
                idempotency_key=key,
                **body.model_dump(),
            )
            .on_conflict_do_nothing(index_elements=["created_by", "idempotency_key"])
            .returning(StockReturn.id)
        )
        row = db.scalars(query).one()
        if created:
            log_event(
                db,
                user,
                row,
                "submitted",
                title="Pengajuan retur",
                description=f"{store.name} · {row.product.name} · {row.qty} unit",
            )
    if any(getattr(row, name) != value for name, value in body.model_dump().items()):
        raise idempotency_key_reused()
    return build_returns(db, [row])[0]
