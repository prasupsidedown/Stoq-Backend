import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from app.core.schemas import Input, NonNegativeQty, Note, Output
from app.modules.stores.schemas import ProductRef, StoreOut

AssignmentStatus = Literal["assigned", "shipped", "received", "received_with_discrepancy", "failed"]


class SalesRef(Output):
    id: uuid.UUID
    name: str


class AssignmentItemOut(Output):
    product: ProductRef
    planned_qty: int
    shipped_qty: int | None
    received_qty: int | None


class AssignmentOut(Output):
    id: uuid.UUID
    proposal_id: uuid.UUID
    store: StoreOut
    sales: SalesRef
    status: AssignmentStatus
    note: str | None
    items: list[AssignmentItemOut]
    created_at: datetime
    shipped_at: datetime | None
    received_at: datetime | None
    failed_at: datetime | None
    failure_reason: str | None
    discrepancy_reviewed_at: datetime | None
    discrepancy_note: str | None


class ReceivedItemIn(Input):
    product_id: uuid.UUID
    received_qty: NonNegativeQty


class ReceiveIn(Input):
    items: list[ReceivedItemIn] = Field(
        min_length=1,
        max_length=50,
        description="Wajib memuat semua produk pengiriman, tidak melebihi jumlah dikirim.",
    )

    @model_validator(mode="after")
    def unique_products(self):
        if len({item.product_id for item in self.items}) != len(self.items):
            raise ValueError("Produk yang sama hanya boleh muncul sekali.")
        return self


class FailDeliveryIn(Input):
    reason: Note


class ReviewDiscrepancyIn(Input):
    note: Note
