"""Isi data demo sintetis: 10 toko, 3 sales, 1 supervisor, 5 produk.

python -m scripts.seed          aman diulang; tidak mengubah stok yang sudah ada
python -m scripts.seed --reset  hapus semua transaksi dan kembalikan stok awal
"""

import argparse
import sys
import uuid

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Connection, create_engine, text

from app.core.config import get_settings

NAMESPACE = uuid.UUID("6f1c9b0e-3c55-4d0c-9a57-0a5b6d1f7a10")
ORG_NAME = "STOQ Demo"

SALES = [
    ("sales@stoq.example", "Sales Demo 1"),
    ("sales2@stoq.example", "Sales Demo 2"),
    ("sales3@stoq.example", "Sales Demo 3"),
]
SUPERVISOR = ("spv@stoq.example", "Supervisor Demo")
STORES = [
    ("Toko Melati", "Jl. Contoh No. 1"),
    ("Toko Kenanga", "Jl. Contoh No. 2"),
    ("Toko Mawar", "Jl. Contoh No. 3"),
    ("Toko Anggrek", "Jl. Contoh No. 4"),
    ("Toko Dahlia", "Jl. Contoh No. 5"),
    ("Toko Cempaka", "Jl. Contoh No. 6"),
    ("Toko Teratai", "Jl. Contoh No. 7"),
    ("Toko Seruni", "Jl. Contoh No. 8"),
    ("Toko Flamboyan", "Jl. Contoh No. 9"),
    ("Toko Bougenville", "Jl. Contoh No. 10"),
]
# sku, nama, satuan, ambang, target, stok gudang
PRODUCTS = [
    ("KRP-01", "Keripik Singkong Original", "pcs", 5, 20, 50),
    ("KRP-02", "Keripik Pisang Cokelat", "pcs", 5, 20, 60),
    ("SMB-01", "Sambal Bawang 150 g", "botol", 4, 12, 40),
    ("KUE-01", "Kue Kering Nastar", "toples", 3, 10, 30),
    ("KOP-01", "Kopi Bubuk 200 g", "pcs", 6, 24, 8),
]
# Baris = toko, kolom = produk. Toko Melati + KRP-01 = 4 mengikuti skenario demo PRD.
STOCK = [
    [4, 14, 9, 7, 18],
    [12, 3, 8, 6, 15],
    [16, 11, 2, 8, 20],
    [9, 15, 10, 0, 17],
    [18, 9, 7, 5, 5],
    [13, 17, 11, 9, 0],
    [7, 12, 6, 4, 19],
    [15, 8, 9, 8, 13],
    [11, 16, 5, 6, 22],
    [19, 10, 12, 7, 16],
]


class SeedSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    supabase_secret_key: str
    seed_password: str
    allow_demo_reset: bool = False


def stable_id(kind: str, key: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, f"{kind}:{key}")


def store_email(index: int) -> str:
    return "toko@stoq.example" if index == 0 else f"toko{index + 1}@stoq.example"


def ensure_auth_users(emails: list[str], settings: SeedSettings) -> dict[str, uuid.UUID]:
    """Buat akun login yang belum ada dan samakan password dengan SEED_PASSWORD."""
    key = settings.supabase_secret_key
    headers = {"apikey": key, "Authorization": f"Bearer {key}"}
    with httpx.Client(base_url=get_settings().auth_url, headers=headers, timeout=30) as http:
        existing: dict[str, str] = {}
        page = 1
        while True:
            response = http.get("/admin/users", params={"page": page, "per_page": 200})
            response.raise_for_status()
            users = response.json()["users"]
            existing |= {user["email"]: user["id"] for user in users}
            if len(users) < 200:
                break
            page += 1

        ids = {}
        for email in emails:
            body = {"password": settings.seed_password, "email_confirm": True}
            if email in existing:
                response = http.put(f"/admin/users/{existing[email]}", json=body)
            else:
                response = http.post("/admin/users", json=body | {"email": email})
            response.raise_for_status()
            ids[email] = uuid.UUID(response.json()["id"])
        return ids


RESET = """
truncate request_allocations, assignment_items, assignments, proposal_items, proposal_revisions,
  proposals, tool_logs, agent_runs, stock_report_items, stock_reports, request_items, requests,
  stock_movements, audit_logs, store_inventory, warehouse_inventory
"""


def seed_database(db: Connection, user_ids: dict[str, uuid.UUID], reset: bool) -> None:
    org_id = stable_id("organization", ORG_NAME)
    if reset:
        # Reset mengosongkan tabel transaksi seluruh database, jadi tolak bila ada organisasi lain.
        others = db.scalar(
            text("select count(*) from organizations where id <> :id"), {"id": org_id}
        )
        if others:
            sys.exit("Reset dibatalkan: ada organisasi selain data demo.")
        db.execute(text(RESET))

    db.execute(
        text("insert into organizations (id, name) values (:id, :name) on conflict do nothing"),
        {"id": org_id, "name": ORG_NAME},
    )

    users = [(*SUPERVISOR, "supervisor")]
    users += [(email, name, "sales") for email, name in SALES]
    users += [(store_email(i), f"Pemilik {name}", "store") for i, (name, _) in enumerate(STORES)]
    db.execute(
        text("""
            insert into users (id, organization_id, name, email, role)
            values (:id, :org, :name, :email, :role)
            on conflict (id) do update set name = excluded.name, role = excluded.role, active = true
        """),
        [
            {"id": user_ids[email], "org": org_id, "name": name, "email": email, "role": role}
            for email, name, role in users
        ],
    )

    for i, (name, address) in enumerate(STORES):
        store_id = stable_id("store", name)
        db.execute(
            text("""
                insert into stores (id, organization_id, name, address, store_user_id)
                values (:id, :org, :name, :address, :user)
                on conflict (id) do update
                  set address = excluded.address, store_user_id = excluded.store_user_id
            """),
            {
                "id": store_id,
                "org": org_id,
                "name": name,
                "address": address,
                "user": user_ids[store_email(i)],
            },
        )
        # Setiap toko punya dua sales; Toko Melati ditangani sales@ dan sales2@.
        for offset in (0, 1):
            db.execute(
                text("""
                    insert into sales_store_assignments (sales_id, store_id)
                    values (:sales, :store) on conflict do nothing
                """),
                {"sales": user_ids[SALES[(i + offset) % len(SALES)][0]], "store": store_id},
            )

    for column, (sku, name, unit, reorder, target, on_hand) in enumerate(PRODUCTS):
        product_id = stable_id("product", sku)
        db.execute(
            text("""
                insert into products (id, organization_id, sku, name, unit)
                values (:id, :org, :sku, :name, :unit) on conflict (id) do nothing
            """),
            {"id": product_id, "org": org_id, "sku": sku, "name": name, "unit": unit},
        )
        db.execute(
            text("""
                with new as (
                  insert into warehouse_inventory (product_id, on_hand) values (:product, :qty)
                  on conflict do nothing returning product_id
                )
                insert into stock_movements
                  (location, product_id, event_type, on_hand_delta, actor_type, idempotency_key)
                select 'warehouse', product_id, 'initial', :qty, 'system',
                       'initial:warehouse:' || product_id from new
            """),
            {"product": product_id, "qty": on_hand},
        )
        for row, (store_name, _) in enumerate(STORES):
            db.execute(
                text("""
                    with new as (
                      insert into store_inventory
                        (store_id, product_id, recorded_qty, reorder_point, target_stock)
                      values (:store, :product, :qty, :reorder, :target)
                      on conflict do nothing returning store_id, product_id
                    )
                    insert into stock_movements (location, store_id, product_id, event_type,
                                                 on_hand_delta, actor_type, idempotency_key)
                    select 'store', store_id, product_id, 'initial', :qty, 'system',
                           'initial:store:' || store_id || ':' || product_id from new
                """),
                {
                    "store": stable_id("store", store_name),
                    "product": product_id,
                    "qty": STOCK[row][column],
                    "reorder": reorder,
                    "target": target,
                },
            )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="hapus semua transaksi demo")
    args = parser.parse_args()

    settings = SeedSettings()
    if args.reset and not settings.allow_demo_reset:
        sys.exit("Reset ditolak: set ALLOW_DEMO_RESET=true hanya di database demo.")

    emails = [SUPERVISOR[0], *(email for email, _ in SALES)]
    emails += [store_email(i) for i in range(len(STORES))]
    user_ids = ensure_auth_users(emails, settings)

    engine = create_engine(get_settings().sqlalchemy_url)
    with engine.begin() as db:
        seed_database(db, user_ids, args.reset)
    print(f"OK: {len(STORES)} toko, {len(SALES)} sales, 1 supervisor, {len(PRODUCTS)} produk.")


if __name__ == "__main__":
    main()
