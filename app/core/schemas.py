import uuid
from typing import Annotated

from fastapi import Header
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.core.errors import AppError, ErrorResponse


class Input(BaseModel):
    """Body request: field yang tidak dikenal ditolak (mencegah mass assignment)."""

    model_config = ConfigDict(extra="forbid")


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# strict: "5", 5.0, dan true bukan jumlah yang sah.
PositiveQty = Annotated[int, Field(strict=True, gt=0, le=1_000_000)]
NonNegativeQty = Annotated[int, Field(strict=True, ge=0, le=1_000_000)]


def _no_nul(value: str) -> str:
    # PostgreSQL tidak bisa menyimpan karakter NUL; tanpa ini hasilnya error 500.
    if "\x00" in value:
        raise ValueError("Teks mengandung karakter yang tidak didukung.")
    return value


Note = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=500),
    AfterValidator(_no_nul),
]

IdempotencyKey = Annotated[
    uuid.UUID,
    Header(
        description="UUID yang dibuat aplikasi sekali per form. Kirim ulang dengan key yang sama "
        "mengembalikan data yang sudah tersimpan, bukan membuat data baru."
    ),
]


def errors(*statuses: int) -> dict:
    return {status: {"model": ErrorResponse} for status in statuses}


READ = {"responses": errors(401, 403, 404, 422)}
WRITE = {"responses": errors(401, 403, 404, 409, 422)}
NOT_IMPLEMENTED = {"responses": errors(401, 403, 404, 409, 422, 501)}


def not_implemented() -> AppError:
    return AppError(501, "NOT_IMPLEMENTED", "Endpoint ini belum tersedia, baru kontraknya.")
