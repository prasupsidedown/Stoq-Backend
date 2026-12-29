"""Alur sesudah approval: antar, serahkan, terima, jemput retur, gagal, dan selisih."""

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from scripts import seed
from tests.fakes import CREATE

SPV, TOKO, SALES = "spv@stoq.example", "toko@stoq.example", "sales@stoq.example"
ANGGREK, SALES2 = "toko4@stoq.example", "sales2@stoq.example"
KRP1 = seed.stable_id("product", "KRP-01")
SMB1 = seed.stable_id("product", "SMB-01")
MELATI = seed.stable_id("store", "Toko Melati")
STORE_ANGGREK = seed.stable_id("store", "Toko Anggrek")

UNBALANCED = """
select (select count(*) from store_inventory i where recorded_qty <> (
          select coalesce(sum(on_hand_delta), 0) from stock_movements m
          where m.store_id = i.store_id and m.product_id = i.product_id))
     + (select count(*) from sales_inventory i where recorded_qty <> (
          select coalesce(sum(on_hand_delta), 0) from stock_movements m
          where m.sales_id = i.sales_id and m.product_id = i.product_id))
     + (select count(*) from warehouse_inventory i where (on_hand, reserved, returned_qty) <> (
          select sum(on_hand_delta), sum(reserved_delta), sum(returned_delta)
          from stock_movements m where m.location = 'warehouse' and m.product_id = i.product_id))
"""


@pytest.fixture(autouse=True)
def ledger(fresh, execute):
    """Setelah setiap skenario, saldo di tiga lokasi harus sama dengan jumlah mutasinya."""
    yield
    assert execute(UNBALANCED) == 0


@pytest.fixture
def stock(execute, user_ids):
    """(gudang, reservasi, retur gudang, stok bawaan sales@, stok Toko Melati) untuk KRP-01."""

    def read(product=KRP1):
        row = {"p": product, "s": MELATI, "u": user_ids[SALES]}
        warehouse = "select {} from warehouse_inventory where product_id = :p"
        return (
            *(execute(warehouse.format(c), p=product) for c in ("on_hand", "reserved")),
            execute(warehouse.format("returned_qty"), p=product),
            execute(
                "select recorded_qty from sales_inventory where sales_id = :u and product_id = :p",
                u=row["u"],
                p=product,
            ),
            execute(
                "select recorded_qty from store_inventory where store_id = :s and product_id = :p",
                s=row["s"],
                p=product,
            ),
        )

    return read


@pytest.fixture
def approve(client, auth, llm, run, proposals):
    """Agent menyusun rencana Rute Utara lalu supervisor menyetujuinya."""

    def go():
        llm(CREATE)
        run()
        plan = proposals()[0]
        url, body = f"/proposals/{plan['id']}/approve", {"revision": plan["revision"]}
        response = client.post(url, json=body, headers=auth(SPV))
        assert response.status_code == 200, response.text
        return response.json()

    return go


@pytest.fixture
def tasks(client, auth):
    def fetch(email=SALES, **params):
        response = client.get("/assignments", headers=auth(email), params=params)
        assert response.status_code == 200, response.text
        return response.json()

    return fetch


@pytest.fixture
def delivery(client, auth, approve, tasks):
    """Tugas kirim 16 KRP-01 ke Toko Melati (skenario demo PRD) dengan request 10 unit."""
    post(client, auth, TOKO, "/requests", items=[{"product_id": str(KRP1), "qty": 10}])
    approve()
    return next(t for t in tasks() if t["destination_store"]["id"] == str(MELATI))


def post(client, auth, email, url, **body):
    headers = auth(email) | {"Idempotency-Key": str(uuid.uuid4())}
    return client.post(url, json=body, headers=headers)


@pytest.fixture
def act(client, auth):
    """act(tugas, "deliver", 16) mengirim hitungan; None berarti tanpa body jumlah."""

    def send(task, action, qty=None, email=SALES, product=KRP1, **body):
        if qty is not None:
            body["items"] = [{"product_id": str(product), "qty": qty}]
        url = f"/assignments/{task['id']}/{action}"
        return client.post(url, json=body or None, headers=auth(email))

    return send


def code(response):
    return response.status_code, response.json()["error"]["code"]


def test_t07_siklus_penuh_dari_request_sampai_diterima(client, auth, delivery, act, stock, tasks):
    def request_status():
        return client.get("/requests", headers=auth(TOKO)).json()[0]["status"]

    assert (delivery["status"], delivery["total_units"]) == ("assigned", 16)
    assert delivery["proposal_code"].startswith("AI-") and delivery["code"].startswith("KIR-")
    assert (stock(), request_status()) == ((50, 16, 0, 6, 4), "approved")

    shipped = act(delivery, "ship").json()
    assert (shipped["status"], shipped["items"][0]["shipped_qty"]) == ("shipped", 16)
    assert (stock(), request_status()) == ((34, 0, 0, 22, 4), "shipped")

    arrived = act(delivery, "deliver", 16).json()
    assert (arrived["status"], arrived["items"][0]["handled_qty"]) == ("arrived", 16)
    assert stock() == (34, 0, 0, 22, 4)

    received = act(delivery, "receive", 16, email=TOKO).json()
    assert (received["status"], received["items"][0]["received_qty"]) == ("received", 16)
    assert received["completed_at"]
    assert (stock(), request_status()) == ((34, 0, 0, 6, 20), "received")
    assert tasks(TOKO) == [received]


def test_t08_selisih_tercatat_lalu_ditinjau(delivery, act, stock):
    act(delivery, "ship")
    act(delivery, "deliver", 16)
    assert code(act(delivery, "review-discrepancy", email=SPV, note="x")) == (409, "INVALID_STATUS")
    body = act(delivery, "receive", 14, email=TOKO, note="Dua bungkus hilang").json()
    assert (body["status"], body["receiver_note"]) == (
        "received_with_discrepancy",
        "Dua bungkus hilang",
    )
    after = stock()
    assert after == (34, 0, 0, 8, 18)  # 2 unit yang hilang masih tercatat dibawa sales

    reviewed = act(delivery, "review-discrepancy", email=SPV, note="Dicek").json()
    assert (reviewed["discrepancy_note"], reviewed["discrepancy_reviewed_at"] is None) == (
        "Dicek",
        False,
    )
    assert act(delivery, "review-discrepancy", email=SPV, note="Dicek").json() == reviewed
    assert code(act(delivery, "review-discrepancy", email=SPV, note="Lain")) == (
        409,
        "ALREADY_REVIEWED",
    )
    assert stock() == after


def test_klik_ganda_dan_kirim_ulang_tidak_menggandakan_stok(delivery, act, stock):
    steps = [("ship", None, SALES), ("deliver", 16, SALES), ("receive", 15, TOKO)]
    for action, qty, email in steps:
        with ThreadPoolExecutor(6) as pool:
            calls = [pool.submit(act, delivery, action, qty, email) for _ in range(6)]
        responses = [call.result() for call in calls]
        assert {r.status_code for r in responses} == {200}
        assert all(r.json() == responses[0].json() for r in responses)
    assert stock() == (34, 0, 0, 7, 19)
    assert act(delivery, "ship").json()["status"] == "received_with_discrepancy"
    # Isi berbeda bukan kirim ulang.
    assert code(act(delivery, "receive", 16, email=TOKO)) == (409, "INVALID_STATUS")
    assert code(act(delivery, "deliver", 1)) == (409, "INVALID_STATUS")
    assert stock() == (34, 0, 0, 7, 19)


def test_status_tidak_bisa_dilompati(delivery, act, stock):
    assert code(act(delivery, "deliver", 16)) == (409, "INVALID_STATUS")
    assert code(act(delivery, "receive", 16, email=TOKO)) == (409, "INVALID_STATUS")
    act(delivery, "ship")
    assert code(act(delivery, "receive", 16, email=TOKO)) == (409, "INVALID_STATUS")
    assert code(act(delivery, "pickup", 1)) == (422, "INVALID_TASK")
    assert stock() == (34, 0, 0, 22, 4)


def test_hitungan_tidak_valid_ditolak(client, auth, delivery, act):
    act(delivery, "ship")
    assert code(act(delivery, "deliver", 17)) == (422, "INVALID_QUANTITY")
    assert code(act(delivery, "deliver", 1, product=SMB1)) == (422, "INVALID_PRODUCT")
    both = [{"product_id": str(p), "qty": 1} for p in (KRP1, SMB1)]
    url = f"/assignments/{delivery['id']}/deliver"
    response = client.post(url, json={"items": both}, headers=auth(SALES))
    assert code(response) == (422, "INVALID_PRODUCT")


def test_tugas_orang_lain_tidak_terlihat(client, auth, delivery, act, tasks):
    url = f"/assignments/{delivery['id']}"
    for email in (SALES2, ANGGREK):
        assert client.get(url, headers=auth(email)).status_code == 404
        assert delivery["id"] not in {t["id"] for t in tasks(email)}
    assert act(delivery, "ship", email=SALES2).status_code == 404
    assert act(delivery, "receive", 16, email=ANGGREK).status_code == 404
    for email in (SALES, TOKO, SPV):
        assert client.get(url, headers=auth(email)).json() == delivery


def test_filter_daftar_tugas(delivery, tasks):
    # Jadwal bawaan 09.00 WIB = 02.00 UTC, jadi tanggalnya sama di kedua zona.
    day = delivery["scheduled_start"][:10]
    assert len(tasks(SPV)) == len(tasks(SPV, date=day, status="assigned", type="delivery")) == 2
    for params in ({"date": "2020-01-01"}, {"status": "shipped"}, {"type": "transfer"}):
        assert tasks(SPV, **params) == []


def test_filter_tanggal_memakai_wib(delivery, tasks, execute):
    execute(
        """update assignments set scheduled_start = '2027-01-04T18:00Z',
             scheduled_end = '2027-01-04T19:00Z' where id = :id""",
        id=delivery["id"],
    )
    assert tasks(date="2027-01-04") == []
    assert [t["id"] for t in tasks(date="2027-01-05")] == [delivery["id"]]


def test_gagal_sebelum_diantar_melepas_reservasi_dan_direncanakan_ulang(
    client, auth, delivery, act, stock, llm, proposals, execute
):
    fake = llm(CREATE)
    failed = act(delivery, "fail", reason="Motor mogok")
    assert (failed.json()["status"], failed.json()["failure_reason"]) == ("failed", "Motor mogok")
    assert stock() == (50, 0, 0, 6, 4)
    runs = "select count(*) from agent_runs where trigger = 'delivery_failed'"
    assert (execute(runs), len(fake.seen)) == (1, 1)
    # Rencana lanjutan tetap menunggu supervisor; belum ada tugas atau reservasi baru.
    [new, _] = proposals()
    assert new["status"] == "pending_approval"
    assert [t["destination_store"]["name"] for t in new["tasks"]] == ["Toko Melati"]
    assert execute("select count(*) from assignments") == 2

    assert act(delivery, "fail", reason="Motor mogok").json() == failed.json()
    assert execute(runs) == 1
    for action, qty in (("ship", None), ("deliver", 16)):
        assert code(act(delivery, action, qty)) == (409, "INVALID_STATUS")


def test_gagal_di_jalan_barang_tetap_dibawa_sales(delivery, act, stock, llm):
    llm(CREATE)
    act(delivery, "ship")
    assert act(delivery, "fail", reason="Toko tutup").json()["status"] == "failed"
    assert stock() == (34, 0, 0, 22, 4)


def test_gagal_tetap_tersimpan_walau_llm_bermasalah(client, auth, delivery, act, llm):
    llm(TimeoutError("x"))
    assert act(delivery, "fail", reason="Toko tutup").json()["status"] == "failed"
    last = client.get("/agent/runs", headers=auth(SPV)).json()[0]
    assert (last["trigger"], last["error_code"]) == ("delivery_failed", "LLM_TIMEOUT")


def test_sudah_diserahkan_tidak_bisa_dilaporkan_gagal(delivery, act):
    act(delivery, "ship")
    act(delivery, "deliver", 16)
    assert code(act(delivery, "fail", reason="x")) == (409, "INVALID_STATUS")


@pytest.fixture
def pickup(client, auth, approve, tasks):
    body = {"product_id": str(KRP1), "qty": 3, "reason": "expired"}
    assert post(client, auth, TOKO, "/returns", **body).status_code == 201
    approve()
    return next(t for t in tasks() if t["type"] == "return_pickup")


def test_retur_masuk_stok_retur_gudang(client, auth, pickup, act, stock):
    assert pickup["code"].startswith("RTR-") and pickup["destination_store"] is None
    assert pickup["return_request"]["reason"] == "expired"
    before = stock()
    assert code(act(pickup, "ship")) == (422, "INVALID_TASK")
    assert code(act(pickup, "pickup", 0)) == (422, "INVALID_QUANTITY")
    done = act(pickup, "pickup", 2, note="Satu sudah dibuang").json()
    assert (done["status"], done["items"][0]["handled_qty"]) == ("picked_up", 2)
    on_hand, reserved, returned, carried, store = before
    assert stock() == (on_hand, reserved, returned + 2, carried, store - 2)
    assert act(pickup, "pickup", 2, note="Satu sudah dibuang").json() == done
    assert client.get("/returns", headers=auth(TOKO)).json()[0]["status"] == "picked_up"


def test_retur_gagal_bisa_direncanakan_ulang(client, auth, pickup, act, llm, proposals):
    llm(CREATE)
    act(pickup, "fail", reason="Toko tutup")
    assert "return_pickup" in {t["type"] for t in proposals()[0]["tasks"]}


def test_transfer_antar_toko(approve, act, execute, tasks, stock):
    # Stok gudang 10 dan Toko Anggrek kelebihan 3; mutasinya dicatat supaya ledger tetap cocok.
    execute("""
        with w as (
          update warehouse_inventory w set on_hand = 10 from warehouse_inventory old
          where old.product_id = w.product_id returning w.product_id, 10 - old.on_hand as delta
        )
        insert into stock_movements
          (location, product_id, event_type, on_hand_delta, actor_type, idempotency_key)
        select 'warehouse', product_id, 'report_validated', delta, 'system', 'test:' || product_id
        from w
    """)
    execute(
        """
        with s as (
          update store_inventory set recorded_qty = 23
          where store_id = :s and product_id = :p returning store_id, product_id
        )
        insert into stock_movements
          (location, store_id, product_id, event_type, on_hand_delta, actor_type, idempotency_key)
        select 'store', store_id, product_id, 'report_validated', 23 - 9, 'system', 'test:store'
        from s
        """,
        s=STORE_ANGGREK,
        p=KRP1,
    )
    approve()
    task = next(t for t in tasks(SPV) if t["type"] == "transfer")
    sales = SALES if task["sales"]["name"] == "Sales Demo 1" else SALES2
    act(task, "ship", email=sales)
    source = "select recorded_qty from store_inventory where store_id = :s and product_id = :p"
    assert execute(source, s=STORE_ANGGREK, p=KRP1) == 20
    act(task, "deliver", 3, email=sales)
    # Toko asal melihat tugasnya tetapi tidak bisa mengonfirmasi penerimaan.
    assert task["id"] in {t["id"] for t in tasks(ANGGREK)}
    assert code(act(task, "receive", 3, email=ANGGREK)) == (403, "FORBIDDEN")
    assert act(task, "receive", 3, email=TOKO).json()["status"] == "received"
    assert stock()[4] == 7


def test_stok_bawaan_kurang_menahan_penerimaan(client, auth, delivery, act, stock):
    """Laporan stok bawaan yang keliru tidak boleh membuat saldo sales negatif."""
    act(delivery, "ship")
    act(delivery, "deliver", 16)
    items = [{"product_id": str(KRP1), "actual_qty": 0}]
    report = post(client, auth, SALES, "/stock-reports", items=items).json()
    client.post(
        f"/stock-reports/{report['id']}/review", json={"decision": "validate"}, headers=auth(SPV)
    )
    assert code(act(delivery, "receive", 16, email=TOKO)) == (409, "INSUFFICIENT_STOCK")
    assert stock() == (34, 0, 0, 0, 4)


def test_riwayat_mencatat_setiap_langkah(client, auth, delivery, act):
    act(delivery, "ship")
    act(delivery, "deliver", 16)
    act(delivery, "receive", 14, email=TOKO)
    rows = client.get("/activities", headers=auth(SALES), params={"entity_type": "assignment"})
    events = [
        (r["event_type"], r["actor"] and r["actor"]["role"])
        for r in rows.json()
        if r["entity_id"] == delivery["id"]
    ]
    assert events == [
        ("received_with_discrepancy", "store"),
        ("arrived", "sales"),
        ("shipped", "sales"),
        ("assigned", None),
    ]
