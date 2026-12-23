import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.core.schemas import Input, Output


class RunIn(Input):
    store_id: uuid.UUID | None = Field(
        default=None, description="Kosongkan untuk menganalisis semua toko."
    )


class ToolLogOut(Output):
    tool_name: str
    status: Literal["succeeded", "failed"]
    result_summary: dict
    error_code: str | None
    started_at: datetime
    finished_at: datetime | None


class AgentRunOut(Output):
    id: uuid.UUID
    store_id: uuid.UUID | None
    trigger: Literal["request", "stock_report", "manual", "revision", "delivery_failed"]
    status: Literal["queued", "running", "succeeded", "failed"]
    summary: str | None
    error_code: str | None
    error_message: str | None
    tools: list[ToolLogOut]
    proposal_ids: list[uuid.UUID]
    created_at: datetime
    finished_at: datetime | None
