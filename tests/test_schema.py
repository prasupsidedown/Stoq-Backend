import uuid

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models import Base
from scripts import seed

STORE = seed.stable_id("store", "Toko Melati")
OTHER_STORE = seed.stable_id("store", "Toko Anggrek")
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
    assert len(tables) == 29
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
    carried = db.scalar(
        text("""
            select count(*) from sales_inventory i
            where recorded_qty <> (select coalesce(sum(on_hand_delta), 0) from stock_movements m
              where m.sales_id = i.sales_id and m.product_id = i.product_id)
        """)
    )
    assert carried == 0


@pytest.mark.parametrize(
    "sql",
    [
        "update warehouse_inventory set on_hand = -1",
        "update warehouse_inventory set reserved = on_hand + 1",
        "update store_inventory set recorded_qty = -1",
        "update sales_inventory set recorded_qty = -1",
    ],
)
def test_database_menolak_stok_tidak_valid(db, sql):
    with pytest.raises(IntegrityError):
        db.execute(text(sql))


def insert(db, table, **values):
    columns, params = ", ".join(values), ", ".join(f":{name}" for name in values)
    query = f"insert into {table} ({columns}) values ({params}) returning *"
    return db.execute(text(query), values).first()


def insert_proposal(db, **values):
    route = seed.stable_id("route", seed.ROUTES[0])
    values = {"route_id": route, "plan_date": "2026-12-23"} | values
    return insert(db, "proposals", **values).id


def test_satu_rencana_aktif_per_rute(db):
    insert_proposal(db)
    with pytest.raises(IntegrityError, match="proposals_one_active_per_route"):
        insert_proposal(db)


def test_proposal_tidak_bisa_dieksekusi_dengan_approval_revisi_lama(db, user_ids):
    approval = {"approved_by": user_ids["spv@stoq.example"], "approved_at": "2026-12-23T00:00Z"}
    with pytest.raises(IntegrityError):
        insert_proposal(db, status="executed", revision=2, approved_revision=1, **approval)


def test_proposal_tidak_bisa_dieksekusi_tanpa_approval(db):
    with pytest.raises(IntegrityError):
        insert_proposal(db, status="executed")


@pytest.fixture
def new_task(db, user_ids):
    def make(position=1, **values):
        return insert(
            db,
            "proposal_tasks",
            proposal_id=make.proposal,
            revision=1,
            position=position,
            sales_id=user_ids["sales@stoq.example"],
            scheduled_start="2026-12-23T02:00Z",
            scheduled_end="2026-12-23T04:00Z",
            **values,
        )

    make.proposal = insert_proposal(db)
    insert(db, "proposal_revisions", proposal_id=make.proposal, revision=1, created_by_type="agent")
    return make


def assign(db, task):
    names = ("type", "sales_id", "source_store_id", "destination_store_id", "return_id")
    names += ("scheduled_start", "scheduled_end")
    values = {name: getattr(task, name) for name in names}
    return insert(db, "assignments", proposal_task_id=task.id, **values)


def test_satu_rencana_memuat_tiga_jenis_tugas(db, user_ids, new_task):
    returned = insert(
        db,
        "returns",
        store_id=STORE,
        product_id=PRODUCT,
        qty=1,
        reason="unsold",
        created_by=user_ids["toko@stoq.example"],
        idempotency_key=uuid.uuid4(),
    )
    tasks = [
        new_task(1, type="delivery", destination_store_id=STORE),
        new_task(2, type="transfer", source_store_id=STORE, destination_store_id=OTHER_STORE),
        new_task(3, type="return_pickup", source_store_id=STORE, return_id=returned.id),
    ]
    assert len({assign(db, task).id for task in tasks}) == 3


def test_satu_tugas_satu_penugasan(db, new_task):
    task = new_task(type="delivery", destination_store_id=STORE)
    assign(db, task)
    with pytest.raises(IntegrityError, match="assignments_proposal_task_id_key"):
        assign(db, task)


@pytest.mark.parametrize(
    "values",
    [
        {"type": "delivery"},
        {"type": "transfer", "destination_store_id": STORE},
        {"type": "transfer", "source_store_id": STORE, "destination_store_id": STORE},
        {"type": "return_pickup", "source_store_id": STORE},
    ],
)
def test_arah_tugas_tidak_valid_ditolak(new_task, values):
    with pytest.raises(IntegrityError):
        new_task(**values)
