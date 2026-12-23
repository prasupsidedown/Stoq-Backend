import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from app.core.schemas import Input, Note, Output, PositiveQty
from app.modules.assignments.schemas import SalesRef
from app.modules.stores.schemas import ProductRef, StoreOut

ProposalStatus = Literal[
    "pending_approval",
    "approved",
    "executed",
    "rejected",
    "needs_revision",
    "execution_failed",
    "blocked",
]
Revision = Annotated[
    int, Field(strict=True, ge=1, description="Revisi yang sedang dilihat supervisor.")
]


class EvidenceOut(Output):
    recorded_qty: int
    observed_qty: int | None
    is_provisional: bool = Field(description="true bila memakai observasi belum tervalidasi.")
    incoming_qty: int
    reorder_point: int
    target_stock: int
    request_need: int
    warehouse_available: int


class ProposalItemOut(Output):
    product: ProductRef
    desired_qty: int
    qty: int
    unmet_qty: int
    evidence: EvidenceOut


class ProposalOut(Output):
    id: uuid.UUID
    run_id: uuid.UUID | None
    store: StoreOut
    sales: SalesRef | None
    revision: int
    status: ProposalStatus
    reason: str | None
    items: list[ProposalItemOut]
    decision_note: str | None
    approved_at: datetime | None
    assignment_id: uuid.UUID | None = Field(description="Terisi setelah status executed.")
    failure_code: str | None
    created_at: datetime
    updated_at: datetime


class ProposalItemIn(Input):
    product_id: uuid.UUID
    qty: PositiveQty


class ProposalPatchIn(Input):
    revision: Revision
    sales_id: uuid.UUID | None = None
    items: list[ProposalItemIn] | None = Field(
        default=None, min_length=1, max_length=50, description="Menggantikan seluruh item."
    )

    @model_validator(mode="after")
    def has_valid_change(self):
        if self.sales_id is None and self.items is None:
            raise ValueError("Isi sales_id atau items.")
        if self.items and len({i.product_id for i in self.items}) != len(self.items):
            raise ValueError("Produk yang sama hanya boleh muncul sekali.")
        return self


class ApproveIn(Input):
    revision: Revision


class DecisionIn(Input):
    revision: Revision
    note: Note
