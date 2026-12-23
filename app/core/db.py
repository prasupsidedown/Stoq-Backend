from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        get_settings().sqlalchemy_url,
        pool_pre_ping=True,
        # Pooler Supabase mode transaksi tidak mendukung prepared statement.
        connect_args={"prepare_threshold": None, "connect_timeout": 10},
    )


def get_db() -> Iterator[Session]:
    """Satu request = satu transaksi: commit bila sukses, rollback bila ada exception."""
    with Session(get_engine(), expire_on_commit=False) as session, session.begin():
        yield session


# scope="function": commit terjadi sebelum respons dikirim, jadi 2xx berarti data tersimpan.
Db = Annotated[Session, Depends(get_db, scope="function")]
