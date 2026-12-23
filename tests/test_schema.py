import uuid

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models import Base
from scripts import seed

STORE = seed.stable_id("store", "Toko Melati")
PRODUCT = seed.stable_id("product", "KRP-01")


@pytest.fixture
def db(engine, user_ids):
    with engine.connect() as connection:
        yield connection
        connection.rollback()


def test_semua_tabel_public_memakai_rls_tanpa_policy(db):
    unprotected = db.scalars(
        text("""
            select relname from pg_class
            where relnamespace = 'public'::regnamespace and relkind = 'r' and not relrowsecurity
        """)
    ).all()
    assert unprotected == []
    assert db.scalar(text("select count(*) from pg_policies where schemaname = 'public'")) == 0


@pytest.mark.parametrize("role", ["anon", "authenticated"])
def test_akses_langsung_supabase_ditolak(engine, user_ids, role):
    tables = inspect(engine).get_table_names(schema="public")
    assert len(tables) == 22
    for table in tables:
        with engine.connect() as db:
            db.execute(text(f"set local role {role}"))
            with pytest.raises(DBAPIError, match="permission denied"):
                db.execute(text(f"select 1 from public.{table}"))


def test_model_orm_cocok_dengan_migrasi(engine, user_ids):
    inspector = inspect(engine)
    for table in Base.metadata.sorted_tables:
        columns = {c["name"]: c["nullable"] for c in inspector.get_columns(table.name)}
        for column in table.columns:
            assert columns[column.name] == column.nullable, f"{table.name}.{column.name}"


def test_seed_sesuai_backlog_dan_skenario_demo(db):
    def count(sql):
        return db.scalar(text(f"select count(*) from {sql}"))

    assert count("stores") == 10
    assert count("products") == 5
    assert count("users where role = 'sales'") == 3
    assert count("users where role = 'supervisor'") == 1
    row = db.execute(
        text("""
            select s.recorded_qty, s.reorder_point, s.target_stock, w.on_hand - w.reserved
            from store_inventory s join warehouse_inventory w using (product_id)
            where store_id = :store and product_id = :product
        """),
        {"store": STORE, "product": PRODUCT},
    ).one()
    assert tuple(row) == (4, 5, 20, 50)


def test_seed_aman_diulang_dan_reset_memulihkan_stok(db, user_ids):
    def snapshot():
        return (
            db.scalar(text("select sum(recorded_qty) from store_inventory")),
            db.scalar(text("select sum(on_hand) from warehouse_inventory")),
            db.scalar(text("select count(*) from stock_movements")),
        )

    initial = snapshot()
    db.execute(text("update warehouse_inventory set on_hand = on_hand + 1"))
    changed = snapshot()
    seed.seed_database(db, user_ids, reset=False)
    assert snapshot() == changed
    seed.seed_database(db, user_ids, reset=True)
    assert snapshot() == initial


def test_ledger_sama_dengan_saldo(db):
    mismatches = db.scalar(
        text("""
            select count(*) from store_inventory i
            where recorded_qty <> (select coalesce(sum(on_hand_delta), 0) from stock_movements m
              where m.store_id = i.store_id and m.product_id = i.product_id)
        """)
    )
    assert mismatches == 0


@pytest.mark.parametrize(
    "sql",
    [
        "update warehouse_inventory set on_hand = -1",
        "update warehouse_inventory set reserved = on_hand + 1",
        "update store_inventory set recorded_qty = -1",
    ],
)
def test_database_menolak_stok_tidak_valid(db, sql):
    with pytest.raises(IntegrityError):
        db.execute(text(sql))


def insert_proposal(db, **values):
    values = {"id": uuid.uuid4(), "store_id": STORE} | values
    columns = ", ".join(values)
    params = ", ".join(f":{name}" for name in values)
    db.execute(text(f"insert into proposals ({columns}) values ({params})"), values)
    return values["id"]


def test_satu_proposal_aktif_per_toko(db):
    insert_proposal(db)
    with pytest.raises(IntegrityError, match="proposals_one_active_per_store"):
        insert_proposal(db)


def test_proposal_tidak_bisa_dieksekusi_dengan_approval_revisi_lama(db, user_ids):
    approval = {"approved_by": user_ids["spv@stoq.example"], "approved_at": "2026-12-23T00:00Z"}
    with pytest.raises(IntegrityError):
        insert_proposal(db, status="executed", revision=2, approved_revision=1, **approval)


def test_proposal_tidak_bisa_dieksekusi_tanpa_approval(db):
    with pytest.raises(IntegrityError):
        insert_proposal(db, status="executed")


def test_satu_proposal_satu_penugasan(db, user_ids):
    proposal = insert_proposal(db)
    db.execute(
        text("""
            insert into proposal_revisions (proposal_id, revision, created_by_type)
            values (:id, 1, 'agent')
        """),
        {"id": proposal},
    )
    insert = text("""
        insert into assignments (proposal_id, proposal_revision, store_id, sales_id)
        values (:id, 1, :store, :sales)
    """)
    params = {"id": proposal, "store": STORE, "sales": user_ids["sales@stoq.example"]}
    db.execute(insert, params)
    with pytest.raises(IntegrityError, match="assignments_proposal_id_key"):
        db.execute(insert, params)
