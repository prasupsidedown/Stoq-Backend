"""Test memakai PostgreSQL sungguhan dari service `test-db`, tidak pernah Supabase.

GoTrue diganti stub; token ditandatangani kunci ES256 khusus test.
"""

import os
import time
import uuid
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parent.parent
# DATABASE_URL sengaja tidak dibaca: nilainya menunjuk ke Supabase.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:54322/postgres"
)

admin_url = make_url(TEST_DATABASE_URL).set(drivername="postgresql+psycopg")
if admin_url.host not in {"127.0.0.1", "localhost"}:
    raise RuntimeError("Test membuat ulang database stoq_test; hanya boleh di server lokal.")
test_url = admin_url.set(database="stoq_test")

os.environ |= {
    "DATABASE_URL": test_url.render_as_string(hide_password=False),
    "SUPABASE_AUTH_URL": "http://auth.test",
    "SUPABASE_PUBLISHABLE_KEY": "",
    "AUTH_JWT_ISSUER": "stoq-test",
    "CORS_ORIGINS": "[]",
    # Test tidak boleh memanggil LLM sungguhan walau .env berisi API key.
    "GROQ_API_KEY": "",
    "DEEPSEEK_API_KEY": "",
    "AGENT_AUTO_RUN": "false",
}

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core import security  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.agent import service as agent_service  # noqa: E402
from app.modules.auth import client as auth_client  # noqa: E402
from scripts import seed  # noqa: E402
from tests.fakes import FakeLLM  # noqa: E402

ROUTE_UTARA = str(seed.stable_id("route", seed.ROUTES[0]))
PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())


@pytest.fixture(scope="session")
def engine():
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as db:
        db.execute(text("drop database if exists stoq_test with (force)"))
        db.execute(text("create database stoq_test"))
        # Data test boleh hilang saat server mati; tidak perlu menunggu disk.
        db.execute(text("alter database stoq_test set synchronous_commit = off"))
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


# Setara seed --reset, tetapi satu perintah tanpa TRUNCATE supaya cepat dijalankan tiap test.
RESTORE = """
delete from request_allocations; delete from assignment_items;
delete from stock_movements where event_type <> 'initial';
update returns set assignment_id = null;
delete from assignments; delete from proposals; delete from agent_runs; delete from returns;
delete from store_visits; delete from stock_reports; delete from requests; delete from audit_logs;
update store_inventory i set recorded_qty = m.on_hand_delta, version = 1
  from stock_movements m where m.store_id = i.store_id and m.product_id = i.product_id;
update sales_inventory i set recorded_qty = m.on_hand_delta, version = 1
  from stock_movements m where m.sales_id = i.sales_id and m.product_id = i.product_id;
update warehouse_inventory w
  set on_hand = m.on_hand_delta, reserved = 0, returned_qty = 0, version = 1
  from stock_movements m where m.location = 'warehouse' and m.product_id = w.product_id;
"""


@pytest.fixture
def fresh(engine, user_ids):
    """Kembalikan stok awal dan hapus transaksi sebelum test yang menulis data."""
    with engine.begin() as db:
        db.exec_driver_sql(RESTORE)


@pytest.fixture
def execute(engine):
    """Jalankan SQL langsung untuk menyiapkan kejadian dari tahap yang belum dibuat."""

    def run(sql, **params):
        with engine.begin() as db:
            result = db.execute(text(sql), params)
            return result.scalar() if result.returns_rows else None

    return run


@pytest.fixture
def make_task(execute, user_ids):
    """Rencana satu tugas KRP-01 untuk Toko Melati, seolah hasil agent dari tahap berikutnya."""
    store = seed.stable_id("store", "Toko Melati")

    def make(
        qty=1,
        sales="sales@stoq.example",
        request_id=None,
        return_id=None,
        status="pending_approval",
    ):
        proposal = execute(
            """insert into proposals (route_id, plan_date, status)
               values (:route, current_date, :status) returning id""",
            route=seed.stable_id("route", seed.ROUTES[0]),
            status=status,
        )
        execute(
            """insert into proposal_revisions (proposal_id, revision, created_by_type)
               values (:id, 1, 'agent')""",
            id=proposal,
        )
        if request_id:
            execute(
                "insert into proposal_requests values (:id, 1, :request)",
                id=proposal,
                request=request_id,
            )
        task = execute(
            """insert into proposal_tasks (proposal_id, revision, position, type, sales_id,
                 source_store_id, destination_store_id, return_id, scheduled_start, scheduled_end)
               values (:id, 1, 1, :type, :sales, :source, :destination, :return, now(),
                       now() + interval '2 hours') returning id""",
            **{
                "id": proposal,
                "type": "return_pickup" if return_id else "delivery",
                "sales": user_ids[sales],
                "source": store if return_id else None,
                "destination": None if return_id else store,
                "return": return_id,
            },
        )
        execute(
            """insert into proposal_task_items (task_id, product_id, desired_qty, qty)
               values (:id, :product, :qty, :qty)""",
            id=task,
            product=seed.stable_id("product", "KRP-01"),
            qty=qty,
        )
        return task

    return make


@pytest.fixture
def make_assignment(execute, make_task):
    """Penugasan dari satu tugas rencana, seolah hasil approval."""

    def make(status, qty=1, request_id=None, allocated=None, **task):
        # 'blocked' supaya rencana ini tidak ikut dihitung sebagai rencana aktif.
        task_id = make_task(qty=qty, status="blocked", **task)
        assignment = execute(
            """insert into assignments (proposal_task_id, type, sales_id, source_store_id,
                 destination_store_id, return_id, scheduled_start, scheduled_end, status)
               select id, type, sales_id, source_store_id, destination_store_id, return_id,
                 scheduled_start, scheduled_end, :status
               from proposal_tasks where id = :task returning id""",
            task=task_id,
            status=status,
        )
        item = execute(
            """insert into assignment_items (assignment_id, product_id, planned_qty)
               values (:id, :product, :qty) returning id""",
            id=assignment,
            product=seed.stable_id("product", "KRP-01"),
            qty=qty,
        )
        if request_id:
            execute(
                """insert into request_allocations
                   select id, :item, :qty from request_items where request_id = :request""",
                item=item,
                qty=allocated or qty,
                request=request_id,
            )
        return assignment

    return make


@pytest.fixture
def llm(monkeypatch):
    def use(*steps):
        fake = FakeLLM(*steps)
        monkeypatch.setattr(agent_service, "get_llm", lambda: fake)
        return fake

    return use


@pytest.fixture
def run(client, auth):
    def post(route=ROUTE_UTARA):
        response = client.post(
            "/agent/runs", json={"route_id": route}, headers=auth(seed.SUPERVISOR[0])
        )
        assert response.status_code == 202, response.text
        runs = client.get("/agent/runs", headers=auth(seed.SUPERVISOR[0])).json()
        return next(r for r in runs if r["id"] == response.json()["id"])

    return post


@pytest.fixture
def proposals(client, auth):
    return lambda: client.get("/proposals", headers=auth(seed.SUPERVISOR[0])).json()
