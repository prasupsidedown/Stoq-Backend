"""Satu-satunya jalan mengubah stok setelah rencana disetujui: saldo dan ledger berubah bersama."""

import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import User

STORE = text("""
    update store_inventory
    set recorded_qty = recorded_qty + :on_hand, version = version + 1, updated_at = now()
    where store_id = :store and product_id = :product and recorded_qty + :on_hand >= 0
    returning version
""")
SALES = text("""
    update sales_inventory
    set recorded_qty = recorded_qty + :on_hand, version = version + 1, updated_at = now()
    where sales_id = :sales and product_id = :product and recorded_qty + :on_hand >= 0
    returning version
""")
# Sales bisa menerima produk yang belum pernah dibawanya.
SALES_IN = text("""
    insert into sales_inventory (sales_id, product_id, recorded_qty)
    values (:sales, :product, :on_hand)
    on conflict (sales_id, product_id) do update
      set recorded_qty = sales_inventory.recorded_qty + excluded.recorded_qty,
          version = sales_inventory.version + 1, updated_at = now()
    returning version
""")
WAREHOUSE = text("""
    update warehouse_inventory
    set on_hand = on_hand + :on_hand, reserved = reserved + :reserved,
        returned_qty = returned_qty + :returned, version = version + 1, updated_at = now()
    where product_id = :product and reserved + :reserved between 0 and on_hand + :on_hand
    returning version
""")
LEDGER = text("""
    insert into stock_movements (location, store_id, sales_id, product_id, event_type,
      on_hand_delta, reserved_delta, returned_delta, assignment_id, report_id,
      actor_type, actor_id, idempotency_key)
    values (:location, :store, :sales, :product, :event, :on_hand, :reserved, :returned,
      :assignment, :report, 'user', :actor, :key)
""")


def move_stock(
    db: Session,
    user: User,
    event: str,
    product_id: uuid.UUID,
    *,
    store_id: uuid.UUID | None = None,
    sales_id: uuid.UUID | None = None,
    on_hand: int = 0,
    reserved: int = 0,
    returned: int = 0,
    assignment_id: uuid.UUID | None = None,
    report_id: uuid.UUID | None = None,
    shortage: str = "Stok tercatat tidak cukup.",
) -> None:
    """Ubah stok satu produk di satu lokasi. Tanpa store_id dan sales_id berarti gudang."""
    if store_id:
        location, statement = "store", STORE
    elif sales_id:
        location, statement = "sales", SALES_IN if on_hand > 0 else SALES
    else:
        location, statement = "warehouse", WAREHOUSE
    params = {
        "store": store_id,
        "sales": sales_id,
        "product": product_id,
        "on_hand": on_hand,
        "reserved": reserved,
        "returned": returned,
    }
    if db.scalar(statement, params) is None:
        raise AppError(409, "INSUFFICIENT_STOCK", shortage, {"product_ids": [str(product_id)]})
    db.execute(
        LEDGER,
        params
        | {
            "location": location,
            "event": event,
            "assignment": assignment_id,
            "report": report_id,
            "actor": user.id,
            # Unik di database: kejadian yang sama tidak bisa mengubah stok dua kali.
            "key": f"{event}:{location}:{assignment_id or report_id}:{product_id}",
        },
    )
