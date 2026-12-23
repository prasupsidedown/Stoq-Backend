import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from app.core.schemas import Input, NonNegativeQty, Note, Output
from app.modules.returns.schemas import ReturnReason
from app.modules.stores.schemas import ProductRef, StoreOut

TaskType = Literal["delivery", "transfer", "return_pickup"]
AssignmentStatus = Literal[
    "assigned",
    "shipped",
    "arrived",
    "received",
    "received_with_discrepancy",
    "picked_up",
    "failed",
]


class SalesRef(Output):
    id: uuid.UUID
    name: str


class AssignmentItemOut(Output):
    product: ProductRef
    planned_qty: int
    shipped_qty: int | None
    handled_qty: int | None = Field(description="Dicatat sales: diserahkan ke toko atau diambil.")
    received_qty: int | None = Field(description="Dikonfirmasi toko penerima.")


class ReturnDetailOut(Output):
    id: uuid.UUID
    code: str = Field(examples=["RET-003"])
    reason: ReturnReason
    reason_note: str | None


class AssignmentOut(Output):
    id: uuid.UUID
    code: str = Field(description="KIR untuk pengiriman, RTR untuk retur.", examples=["KIR-024"])
    type: TaskType
    proposal_id: uuid.UUID
    proposal_code: str = Field(examples=["AI-022"])
    source_store: StoreOut | None = Field(description="null berarti dari gudang.")
    destination_store: StoreOut | None = Field(description="null berarti ke gudang.")
    sales: SalesRef
    status: AssignmentStatus
    scheduled_start: datetime
    scheduled_end: datetime
    total_units: int
    items: list[AssignmentItemOut]
    return_request: ReturnDetailOut | None = Field(description="Terisi untuk return_pickup.")
    sales_note: str | None
    receiver_note: str | None
    created_at: datetime
    shipped_at: datetime | None
    arrived_at: datetime | None
    completed_at: datetime | None
    failed_at: datetime | None
    failure_reason: str | None
    discrepancy_reviewed_at: datetime | None
    discrepancy_note: str | None


class CountedItemIn(Input):
    product_id: uuid.UUID
    qty: NonNegativeQty


class CountIn(Input):
    """Hasil hitung barang oleh sales atau toko."""

    items: list[CountedItemIn] = Field(
        min_length=1,
        max_length=50,
        description="Wajib memuat semua produk tugas, tidak melebihi jumlah yang ditugaskan.",
    )
    note: Note | None = Field(default=None, description="Catatan selisih.")

    @model_validator(mode="after")
    def unique_products(self):
        if len({item.product_id for item in self.items}) != len(self.items):
            raise ValueError("Produk yang sama hanya boleh muncul sekali.")
        return self


class FailIn(Input):
    reason: Note


class ReviewDiscrepancyIn(Input):
    note: Note
