import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.core.schemas import Input, Output
from app.modules.auth.schemas import RouteRef, StoreRef


class RunIn(Input):
    route_id: uuid.UUID | None = Field(
        default=None, description="Kosongkan untuk menganalisis semua rute."
    )


class ToolLogOut(Output):
    tool_name: str
    status: Literal["succeeded", "failed"]
    result_summary: dict
    error_code: str | None
    started_at: datetime
    finished_at: datetime | None


class FindingOut(Output):
    type: Literal["low_stock", "redistribution", "return_ready"]
    store: StoreRef = Field(description="Toko yang membutuhkan tindakan.")
    title: str = Field(examples=["Stok menipis"])
    recommendation: str = Field(examples=["Isi ulang 16 unit"])
    units: int


class AgentRunOut(Output):
    id: uuid.UUID
    route: RouteRef | None
    trigger: Literal["request", "stock_report", "manual", "revision", "delivery_failed"]
    status: Literal["queued", "running", "succeeded", "failed"]
    summary: str | None
    findings: list[FindingOut]
    error_code: str | None
    error_message: str | None
    tools: list[ToolLogOut]
    proposal_ids: list[uuid.UUID]
    created_at: datetime
    finished_at: datetime | None
