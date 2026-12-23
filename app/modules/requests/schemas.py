import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from app.core.schemas import Input, Note, Output, PositiveQty
from app.modules.auth.schemas import StoreRef
from app.modules.stores.schemas import ProductRef

RequestStatus = Literal["submitted", "planned", "approved", "shipped", "received", "rejected"]


class RequestItemIn(Input):
    product_id: uuid.UUID
    qty: PositiveQty


class RequestIn(Input):
    items: list[RequestItemIn] = Field(min_length=1, max_length=50)
    note: Note | None = None

    @model_validator(mode="after")
    def unique_products(self):
        if len({item.product_id for item in self.items}) != len(self.items):
            raise ValueError("Produk yang sama hanya boleh muncul sekali.")
        return self


class RequestItemOut(Output):
    product: ProductRef
    requested_qty: int
    allocated_qty: int
    received_qty: int


class RequestOut(Output):
    id: uuid.UUID
    code: str = Field(examples=["REQ-012"])
    store: StoreRef
    status: RequestStatus
    is_partial: bool = Field(description="true bila baru sebagian jumlah yang teralokasi.")
    note: str | None
    rejection_reason: str | None
    items: list[RequestItemOut]
    created_at: datetime


class RejectRequestIn(Input):
    reason: Note
