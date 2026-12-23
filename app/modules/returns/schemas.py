import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from app.core.schemas import Input, Note, Output, PositiveQty
from app.modules.auth.schemas import StoreRef
from app.modules.stores.schemas import ProductRef

ReturnStatus = Literal["submitted", "planned", "scheduled", "picked_up"]
ReturnReason = Literal["damaged_packaging", "unsold", "expired", "other"]


class ReturnIn(Input):
    product_id: uuid.UUID
    qty: PositiveQty
    reason: ReturnReason
    reason_note: Note | None = Field(default=None, description="Wajib bila reason = other.")
    assignment_id: uuid.UUID | None = Field(
        default=None, description="Pengiriman asal barang, bila diketahui."
    )

    @model_validator(mode="after")
    def other_needs_note(self):
        if self.reason == "other" and self.reason_note is None:
            raise ValueError("Jelaskan alasan retur di reason_note.")
        return self


class ReturnOut(Output):
    id: uuid.UUID
    code: str = Field(examples=["RET-003"])
    store: StoreRef
    product: ProductRef
    qty: int
    reason: ReturnReason
    reason_note: str | None
    assignment_id: uuid.UUID | None
    status: ReturnStatus = Field(
        description="submitted: dalam peninjauan; planned: masuk rencana AI; "
        "scheduled: disetujui dan menunggu dijemput; picked_up: sudah diambil sales."
    )
    created_at: datetime
