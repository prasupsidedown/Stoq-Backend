import uuid
from datetime import UTC, datetime, timedelta

from pydantic import AwareDatetime, Field, field_validator

from app.core.schemas import Input, Note, Output
from app.modules.auth.schemas import StoreRef
from app.modules.stock_reports.schemas import ReporterOut


class VisitIn(Input):
    store_id: uuid.UUID
    visited_at: AwareDatetime
    result: Note = Field(examples=["Bertemu penanggung jawab toko"])
    note: Note | None = None

    @field_validator("visited_at")
    @classmethod
    def not_in_future(cls, value: datetime) -> datetime:
        # Toleransi untuk jam ponsel yang sedikit lebih cepat dari server.
        if value > datetime.now(UTC) + timedelta(minutes=5):
            raise ValueError("Waktu kunjungan tidak boleh di masa depan.")
        return value


class VisitOut(Output):
    id: uuid.UUID
    store: StoreRef
    sales: ReporterOut
    visited_at: datetime
    result: str
    note: str | None
    created_at: datetime
