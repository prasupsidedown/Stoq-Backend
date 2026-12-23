import uuid
from collections.abc import Callable
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.db import Db
from app.core.errors import AppError, forbidden, unauthenticated
from app.models import User

# Hanya algoritma asimetris: kunci publik tidak bisa dipakai untuk memalsukan token.
ALGORITHMS = ["ES256", "RS256"]
# Jam server backend dan Supabase bisa berselisih; tanpa ini token yang baru terbit ditolak.
CLOCK_SKEW_SECONDS = 10

bearer = HTTPBearer(auto_error=False, description="access_token dari POST /auth/login")


@lru_cache
def get_jwks_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{get_settings().auth_url}/.well-known/jwks.json", timeout=5)


def verify_token(token: str) -> uuid.UUID:
    """Kembalikan user id dari access token yang sah."""
    try:
        key = get_jwks_client().get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token,
            key,
            algorithms=ALGORITHMS,
            audience="authenticated",
            issuer=get_settings().jwt_issuer,
            leeway=CLOCK_SKEW_SECONDS,
            options={"require": ["exp", "sub", "aud", "iss"]},
        )
        return uuid.UUID(claims["sub"])
    except jwt.PyJWKClientConnectionError as exc:
        raise AppError(503, "AUTH_UNAVAILABLE", "Layanan login sedang tidak tersedia.") from exc
    except (jwt.PyJWTError, ValueError) as exc:
        raise unauthenticated() from exc


def load_active_user(db: Db, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None or not user.active:
        raise AppError(403, "ACCOUNT_INACTIVE", "Akun tidak aktif atau belum terdaftar.")
    return user


def get_access_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    if credentials is None:
        raise unauthenticated("Login diperlukan.")
    return credentials.credentials


AccessToken = Annotated[str, Depends(get_access_token)]


def get_current_user(token: AccessToken, db: Db) -> User:
    return load_active_user(db, verify_token(token))


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(*roles: str) -> Callable[[User], User]:
    """Role dibaca dari database pada setiap request, bukan dari klaim token."""

    def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise forbidden()
        return user

    return check


StoreUser = Annotated[User, Depends(require_role("store"))]
SalesUser = Annotated[User, Depends(require_role("sales"))]
SupervisorUser = Annotated[User, Depends(require_role("supervisor"))]
StoreOrSupervisor = Annotated[User, Depends(require_role("store", "supervisor"))]
StoreOrSales = Annotated[User, Depends(require_role("store", "sales"))]
SalesOrSupervisor = Annotated[User, Depends(require_role("sales", "supervisor"))]
