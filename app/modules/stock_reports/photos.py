from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from app.core.errors import AppError

MAX_BYTES = 2 * 1024 * 1024
MEDIA_TYPES = ("image/jpeg", "image/png", "image/webp")


@dataclass(frozen=True)
class Photo:
    content_type: str
    content: bytes


def detect_media_type(content: bytes) -> str | None:
    """Kenali format dari isi file; header Content-Type dari klien tidak dipercaya."""
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


async def read_photo(request: Request) -> Photo:
    # Dibaca bertahap supaya body besar dihentikan sebelum memenuhi memori.
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > MAX_BYTES:
            raise AppError(413, "PHOTO_TOO_LARGE", "Ukuran foto maksimal 2 MB.")
    media_type = detect_media_type(content)
    if media_type is None:
        raise AppError(415, "UNSUPPORTED_PHOTO", "Foto harus berformat JPEG, PNG, atau WebP.")
    return Photo(media_type, bytes(content))


UploadedPhoto = Annotated[Photo, Depends(read_photo)]
