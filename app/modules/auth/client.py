"""Klien tipis untuk Supabase Auth (GoTrue)."""

from functools import lru_cache

import httpx

from app.core.config import get_settings
from app.core.errors import AppError


@lru_cache
def get_http() -> httpx.Client:
    settings = get_settings()
    headers = {}
    if settings.supabase_publishable_key:
        headers["apikey"] = settings.supabase_publishable_key
    return httpx.Client(base_url=settings.auth_url, headers=headers, timeout=10)


def _post(path: str, **kwargs) -> httpx.Response:
    try:
        response = get_http().post(path, **kwargs)
    except httpx.HTTPError as exc:
        raise _unavailable() from exc
    if response.status_code == 429:
        raise AppError(429, "RATE_LIMITED", "Terlalu banyak percobaan. Coba lagi nanti.")
    if response.status_code >= 500:
        raise _unavailable()
    return response


def _unavailable() -> AppError:
    return AppError(503, "AUTH_UNAVAILABLE", "Layanan login sedang tidak tersedia.")


def password_grant(email: str, password: str) -> dict | None:
    response = _post(
        "/token", params={"grant_type": "password"}, json={"email": email, "password": password}
    )
    return response.json() if response.is_success else None


def refresh_grant(refresh_token: str) -> dict | None:
    response = _post(
        "/token", params={"grant_type": "refresh_token"}, json={"refresh_token": refresh_token}
    )
    return response.json() if response.is_success else None


def revoke_session(access_token: str) -> None:
    # 401/403/404 berarti sesi memang sudah tidak ada; hasil akhirnya sama.
    _post(
        "/logout",
        params={"scope": "local"},
        headers={"Authorization": f"Bearer {access_token}"},
    )
