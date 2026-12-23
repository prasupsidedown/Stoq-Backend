"""Model ORM. Sumber kebenaran skema adalah folder migrations/, bukan file ini."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, FetchedValue, ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    name: Mapped[str]


class Store(Base):
    __tablename__ = "stores"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str]
    address: Mapped[str]
    store_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    active: Mapped[bool]


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str]
    email: Mapped[str]
    role: Mapped[str]
    active: Mapped[bool]

    organization: Mapped[Organization] = relationship(lazy="joined")
    store: Mapped[Store | None] = relationship(foreign_keys=Store.store_user_id)


class SalesStore(Base):
    __tablename__ = "sales_store_assignments"

    sales_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id"), primary_key=True)


class Product(Base):
    __tablename__ = "products"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    sku: Mapped[str]
    name: Mapped[str]
    unit: Mapped[str]


class StoreInventory(Base):
    __tablename__ = "store_inventory"

    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id"), primary_key=True)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), primary_key=True)
    recorded_qty: Mapped[int]
    reorder_point: Mapped[int]
    target_stock: Mapped[int]
    version: Mapped[int]
    updated_at: Mapped[datetime]

    product: Mapped[Product] = relationship()


class StockRequest(Base):
    __tablename__ = "requests"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id"))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str | None]
    idempotency_key: Mapped[uuid.UUID]
    rejected_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    rejected_at: Mapped[datetime | None]
    rejection_reason: Mapped[str | None]
    created_at: Mapped[datetime]

    store: Mapped[Store] = relationship()
    items: Mapped[list["StockRequestItem"]] = relationship()


class StockRequestItem(Base):
    __tablename__ = "request_items"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=FetchedValue())
    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("requests.id"))
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"))
    requested_qty: Mapped[int]

    product: Mapped[Product] = relationship()


class StockReport(Base):
    __tablename__ = "stock_reports"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id"))
    reporter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    source: Mapped[str]
    status: Mapped[str]
    note: Mapped[str | None]
    idempotency_key: Mapped[uuid.UUID]
    observed_at: Mapped[datetime]
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None]
    review_note: Mapped[str | None]

    store: Mapped[Store] = relationship()
    reporter: Mapped[User] = relationship(foreign_keys=reporter_id)
    items: Mapped[list["StockReportItem"]] = relationship()


class StockReportItem(Base):
    __tablename__ = "stock_report_items"

    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_reports.id"), primary_key=True)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), primary_key=True)
    actual_qty: Mapped[int]
    recorded_qty: Mapped[int]
    base_inventory_version: Mapped[int]

    product: Mapped[Product] = relationship()

    @property
    def difference(self) -> int:
        return self.actual_qty - self.recorded_qty
