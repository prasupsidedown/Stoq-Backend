"""Test memakai PostgreSQL sungguhan di database `stoq_test`, terpisah dari data lokal.

GoTrue diganti stub; token ditandatangani kunci ES256 khusus test.
"""

import os
import time
import uuid
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parent.parent
BASE_URL = os.environ.get("DATABASE_URL") or dotenv_values(ROOT / ".env").get("DATABASE_URL")
if not BASE_URL:
    raise RuntimeError("Jalankan `python scripts/init_env.py` dan `docker compose up -d db`.")

admin_url = make_url(BASE_URL).set(drivername="postgresql+psycopg")
if admin_url.host not in {"127.0.0.1", "localhost", "db"}:
    raise RuntimeError("Test membuat ulang database stoq_test; hanya boleh di server lokal.")
test_url = admin_url.set(database="stoq_test")

os.environ |= {
    "DATABASE_URL": test_url.render_as_string(hide_password=False),
    "SUPABASE_AUTH_URL": "http://auth.test",
    "SUPABASE_PUBLISHABLE_KEY": "",
    "AUTH_JWT_ISSUER": "stoq-test",
    "CORS_ORIGINS": "[]",
}

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core import security  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.auth import client as auth_client  # noqa: E402
from scripts import seed  # noqa: E402

PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())


@pytest.fixture(scope="session")
def engine():
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as db:
        db.execute(text("drop database if exists stoq_test with (force)"))
        db.execute(text("create database stoq_test"))
    admin.dispose()

    engine = create_engine(test_url)
    with engine.begin() as db:
        db.exec_driver_sql((ROOT / "docker/db-init.sql").read_text(encoding="utf-8"))
        db.exec_driver_sql("create table auth.users (id uuid primary key, email text)")
    config = Config(ROOT / "alembic.ini")
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.attributes["url"] = test_url
    command.upgrade(config, "head")
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def user_ids(engine):
    """Data demo asli dari scripts/seed.py; hanya pembuatan akun GoTrue yang diganti."""
    emails = [seed.SUPERVISOR[0], *(email for email, _ in seed.SALES)]
    emails += [seed.store_email(i) for i in range(len(seed.STORES))]
    ids = {email: uuid.uuid4() for email in emails}
    with engine.begin() as db:
        db.execute(
            text("insert into auth.users (id, email) values (:id, :email)"),
            [{"id": id_, "email": email} for email, id_ in ids.items()],
        )
        seed.seed_database(db, ids, reset=False)
    return ids


@pytest.fixture
def make_token():
    def make(user_id, key=PRIVATE_KEY, algorithm="ES256", **overrides):
        claims = {
            "sub": str(user_id),
            "aud": "authenticated",
            "iss": "stoq-test",
            "exp": int(time.time()) + 600,
        } | overrides
        return jwt.encode(claims, key, algorithm=algorithm)

    return make


@pytest.fixture
def client(user_ids, monkeypatch):
    class Jwks:
        def get_signing_key_from_jwt(self, token):
            jwt.get_unverified_header(token)
            return type("Key", (), {"key": PRIVATE_KEY.public_key()})

    monkeypatch.setattr(security, "get_jwks_client", Jwks)
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def auth(user_ids, make_token):
    """auth("spv@stoq.example") -> header Authorization."""
    return lambda email: {"Authorization": f"Bearer {make_token(user_ids[email])}"}


@pytest.fixture
def fake_gotrue(monkeypatch, user_ids, make_token):
    def grant(email, password):
        if password != "benar" or email not in user_ids:
            return None
        return {
            "access_token": make_token(user_ids[email]),
            "refresh_token": "refresh",
            "expires_in": 3600,
        }

    monkeypatch.setattr(auth_client, "password_grant", grant)
