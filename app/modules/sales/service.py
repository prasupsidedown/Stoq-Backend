import uuid
from collections.abc import Collection

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError
from app.models import Product, SalesInventory, User
from app.modules.sales.schemas import CarriedItemOut, CarriedStockOut


def get_carried_stock(
    db: Session, user: User, product_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, SalesInventory]:
    """Baris stok bawaan untuk produk yang diminta; tolak produk yang tidak dibawa sales ini."""
    rows = db.scalars(
        select(SalesInventory).where(
            SalesInventory.sales_id == user.id, SalesInventory.product_id.in_(product_ids)
        )
    )
    stock = {row.product_id: row for row in rows}
    unknown = [str(id_) for id_ in product_ids if id_ not in stock]
    if unknown:
        raise AppError(
            422,
            "INVALID_PRODUCT",
            "Ada produk yang tidak ada di stok bawaan Anda.",
            {"product_ids": unknown},
        )
    return stock


def carried_stock(db: Session, user: User) -> CarriedStockOut:
    rows = db.scalars(
        select(SalesInventory)
        .join(SalesInventory.product)
        .where(SalesInventory.sales_id == user.id)
        .options(joinedload(SalesInventory.product))
        .order_by(Product.name)
    ).all()
    return CarriedStockOut(
        total_units=sum(row.recorded_qty for row in rows),
        items=[CarriedItemOut.model_validate(row) for row in rows],
    )
