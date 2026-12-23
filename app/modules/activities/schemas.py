import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.core.schemas import Output
from app.modules.auth.schemas import Role

EntityType = Literal["request", "stock_report", "return", "visit", "proposal", "assignment"]


class ActorOut(Output):
    id: uuid.UUID
    name: str
    role: Role


class ActivityOut(Output):
    id: int = Field(description="Kirim id terkecil sebagai `before` untuk halaman berikutnya.")
    entity_type: EntityType
    entity_id: uuid.UUID
    event_type: str
    code: str | None = Field(examples=["AI-022"])
    title: str
    description: str
    actor_type: Literal["user", "agent", "system"]
    actor: ActorOut | None = Field(description="null bila pelakunya agent atau sistem.")
    created_at: datetime
