import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from app.core.schemas import Input, Note, Output, PositiveQty
from app.modules.assignments.schemas import SalesRef, TaskType
from app.modules.auth.schemas import RouteRef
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
    source_available: int = Field(description="Stok yang bisa diambil dari gudang atau toko asal.")


class TaskItemOut(Output):
    product: ProductRef
    desired_qty: int
    qty: int
    unmet_qty: int
    evidence: EvidenceOut | None = Field(description="null untuk pengambilan retur.")


class ProposalTaskOut(Output):
    id: uuid.UUID
    type: TaskType
    source_store: StoreOut | None = Field(description="null berarti dari gudang.")
    destination_store: StoreOut | None = Field(description="null berarti ke gudang.")
    sales: SalesRef
    scheduled_start: datetime
    scheduled_end: datetime
    total_units: int
    reason: str | None
    items: list[TaskItemOut]
    return_id: uuid.UUID | None
    assignment_id: uuid.UUID | None = Field(description="Terisi setelah rencana dieksekusi.")


class ProposalOut(Output):
    id: uuid.UUID
    code: str = Field(examples=["AI-022"])
    run_id: uuid.UUID | None
    route: RouteRef
    plan_date: date
    revision: int
    status: ProposalStatus
    tasks: list[ProposalTaskOut]
    request_ids: list[uuid.UUID] = Field(description="Permintaan toko yang tercakup.")
    decision_note: str | None
    approved_at: datetime | None
    failure_code: str | None
    blockers: list[str] = Field(
        description="Alasan rencana pending_approval tidak bisa disetujui dengan data saat ini. "
        "Kosong untuk status lain."
    )
    created_at: datetime
    updated_at: datetime


class TaskItemIn(Input):
    product_id: uuid.UUID
    qty: PositiveQty


class TaskPatchIn(Input):
    task_id: uuid.UUID
    sales_id: uuid.UUID | None = None
    scheduled_start: AwareDatetime | None = None
    scheduled_end: AwareDatetime | None = None
    items: list[TaskItemIn] | None = Field(
        default=None, min_length=1, max_length=50, description="Menggantikan seluruh item tugas."
    )

    @model_validator(mode="after")
    def has_valid_change(self):
        if not self.model_fields_set - {"task_id"}:
            raise ValueError("Isi minimal satu perubahan tugas.")
        if self.items and len({i.product_id for i in self.items}) != len(self.items):
            raise ValueError("Produk yang sama hanya boleh muncul sekali.")
        return self


class ProposalPatchIn(Input):
    revision: Revision
    tasks: list[TaskPatchIn] = Field(
        min_length=1, max_length=50, description="Hanya tugas yang diubah."
    )

    @model_validator(mode="after")
    def unique_tasks(self):
        if len({task.task_id for task in self.tasks}) != len(self.tasks):
            raise ValueError("Tugas yang sama hanya boleh muncul sekali.")
        return self


class ApproveIn(Input):
    revision: Revision


class DecisionIn(Input):
    revision: Revision
    note: Note
