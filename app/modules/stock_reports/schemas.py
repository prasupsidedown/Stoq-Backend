import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from app.core.schemas import Input, NonNegativeQty, Note, Output
from app.modules.auth.schemas import StoreRef
from app.modules.stores.schemas import ProductRef

ReportStatus = Literal["pending", "validated", "rejected", "stale"]


class StockReportItemIn(Input):
    product_id: uuid.UUID
    actual_qty: NonNegativeQty


class StockReportIn(Input):
    store_id: uuid.UUID
    items: list[StockReportItemIn] = Field(min_length=1, max_length=50)
    note: Note | None = None

    @model_validator(mode="after")
    def unique_products(self):
        if len({item.product_id for item in self.items}) != len(self.items):
            raise ValueError("Produk yang sama hanya boleh muncul sekali.")
        return self


class StockReportItemOut(Output):
    product: ProductRef
    actual_qty: int
    recorded_qty: int = Field(description="Stok tercatat saat laporan dibuat.")
    difference: int = Field(description="actual_qty - recorded_qty")


class ReporterOut(Output):
    id: uuid.UUID
    name: str


class StockReportOut(Output):
    id: uuid.UUID
    store: StoreRef
    reporter: ReporterOut
    source: Literal["store", "sales"]
    status: ReportStatus
    note: str | None
    review_note: str | None
    items: list[StockReportItemOut]
    observed_at: datetime
    reviewed_at: datetime | None


class ReviewReportIn(Input):
    decision: Literal["approve", "reject"]
    note: Note | None = None

    @model_validator(mode="after")
    def reject_needs_note(self):
        if self.decision == "reject" and self.note is None:
            raise ValueError("Catatan wajib diisi saat menolak laporan.")
        return self
