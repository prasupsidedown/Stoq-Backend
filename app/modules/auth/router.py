from fastapi import APIRouter, Response

from app.core.db import Db
from app.core.errors import AppError, unauthenticated
from app.core.schemas import errors
from app.core.security import AccessToken, CurrentUser, load_active_user, verify_token
from app.modules.auth import client
from app.modules.auth.schemas import LoginIn, RefreshIn, SessionOut, UserOut

router = APIRouter(tags=["Auth"])


def _session(db: Db, grant: dict) -> SessionOut:
    user = load_active_user(db, verify_token(grant["access_token"]))
    return SessionOut(
        access_token=grant["access_token"],
        refresh_token=grant["refresh_token"],
        expires_in=grant["expires_in"],
        user=UserOut.model_validate(user),
    )


@router.post("/auth/login", summary="Login", responses=errors(401, 403, 422, 429, 503))
def login(body: LoginIn, db: Db) -> SessionOut:
    grant = client.password_grant(body.email, body.password.get_secret_value())
    if grant is None:
        # Pesan sama untuk email tidak terdaftar dan password salah.
        raise AppError(401, "INVALID_CREDENTIALS", "Email atau password salah.")
    return _session(db, grant)


@router.post("/auth/refresh", summary="Perpanjang sesi", responses=errors(401, 403, 422, 429, 503))
def refresh(body: RefreshIn, db: Db) -> SessionOut:
    grant = client.refresh_grant(body.refresh_token.get_secret_value())
    if grant is None:
        raise unauthenticated()
    return _session(db, grant)


@router.post(
    "/auth/logout",
    summary="Logout",
    status_code=204,
    responses=errors(401, 429, 503),
    description="Mencabut refresh token sesi ini. Aplikasi wajib menghapus kedua token; "
    "access_token yang sudah terbit tetap berlaku sampai kedaluwarsa.",
)
def logout(token: AccessToken) -> Response:
    client.revoke_session(token)
    return Response(status_code=204)


@router.get("/me", summary="Profil sesi", responses=errors(401, 403, 503))
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
