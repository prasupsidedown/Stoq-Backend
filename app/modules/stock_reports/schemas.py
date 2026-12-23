import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from app.core.schemas import Input, NonNegativeQty, Note, Output
from app.modules.auth.schemas import StoreRef
from app.modules.stores.schemas import ProductRef

ReportStatus = Literal["pending", "validated", "revision_requested"]


class StockReportItemIn(Input):
    product_id: uuid.UUID
    actual_qty: NonNegativeQty


class StockReportIn(Input):
    store_id: uuid.UUID | None = Field(
        default=None,
        description="Toko yang dihitung stoknya. Bila kosong: sales melaporkan stok bawaannya, "
        "toko melaporkan stok tokonya sendiri.",
    )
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


class PhotoOut(Output):
    position: int
    content_type: str


class StockReportOut(Output):
    id: uuid.UUID
    code: str = Field(examples=["LPR-021"])
    store: StoreRef | None = Field(description="null untuk laporan stok bawaan sales.")
    reporter: ReporterOut
    source: Literal["store", "sales"]
    status: ReportStatus
    note: str | None
    review_note: str | None
    items: list[StockReportItemOut]
    photos: list[PhotoOut] = Field(
        description="Unduh lewat GET /stock-reports/{id}/photos/{position}."
    )
    observed_at: datetime
    reviewed_at: datetime | None


class ReviewReportIn(Input):
    decision: Literal["validate", "request_revision"]
    note: Note | None = None

    @model_validator(mode="after")
    def revision_needs_note(self):
        if self.decision == "request_revision" and self.note is None:
            raise ValueError("Catatan wajib diisi saat meminta perbaikan.")
        return self
