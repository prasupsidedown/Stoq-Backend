import json
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import get_settings
from app.modules.agent.rules import Need, allocate, explain, plan_transfers
from scripts import seed
from tests.fakes import CREATE

SPV, TOKO = "spv@stoq.example", "toko@stoq.example"
UTARA, TENGAH, SELATAN = (str(seed.stable_id("route", name)) for name in seed.ROUTES)
KRP1 = str(seed.stable_id("product", "KRP-01"))
STORE_A, STORE_B, PRODUCT, ROUTE = (uuid.UUID(int=i) for i in range(1, 5))

pytestmark = pytest.mark.usefixtures("fresh")


def need(store=STORE_A, **values):
    base = {
        "store_id": store,
        "product_id": PRODUCT,
        "route_id": ROUTE,
        "recorded_qty": 4,
        "observed_qty": None,
        "incoming_qty": 0,
        "outgoing_qty": 0,
        "return_qty": 0,
        "reorder_point": 5,
        "target_stock": 20,
        "request_need": 0,
        "oldest_request": None,
    }
    return Need(**base | values)


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ({"request_need": 10}, 16),  # T02: 16, bukan 26
        ({"request_need": 30}, 30),
        ({"recorded_qty": 6}, 0),
        ({"recorded_qty": 6, "request_need": 3}, 3),
        ({"incoming_qty": 16}, 0),
        ({"recorded_qty": 9, "observed_qty": 4}, 16),  # T15
        ({"recorded_qty": 9, "outgoing_qty": 5}, 16),
    ],
)
def test_jumlah_kebutuhan(values, expected):
    assert need(**values).desired_qty == expected


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ({}, "Stok 4, target 20, jadi perlu 16."),
        (
            {"request_need": 10},
            "Stok 4, target 20, jadi perlu 16. Permintaan toko 10 sudah termasuk.",
        ),
        ({"request_need": 30}, "Toko meminta 30. Stok 4, target 20."),
        ({"recorded_qty": 6, "request_need": 3}, "Toko meminta 3. Stok 6, target 20."),
        (
            {"recorded_qty": 9, "observed_qty": 4},
            "Stok 4 menurut laporan yang belum divalidasi, target 20, jadi perlu 16.",
        ),
        (
            {"recorded_qty": 6, "outgoing_qty": 5, "incoming_qty": 2},
            "Stok 6, 5 akan dipindah ke toko lain, 2 sedang menuju toko, target 20, jadi perlu 17.",
        ),
        ({"recorded_qty": 9}, "Stok 9, batas minimum 5, jadi belum perlu diisi."),
    ],
)
def test_penjelasan_kebutuhan(values, expected):
    assert explain(need(**values)) == expected


def test_t12_stok_terbatas_dibagi_menurut_prioritas():
    now = datetime.now(UTC)
    empty, low = need(STORE_B, recorded_qty=0), need(STORE_A)
    assert allocate([low, empty], {PRODUCT: 25}) == {
        (STORE_B, PRODUCT): 20,
        (STORE_A, PRODUCT): 5,
    }
    old = need(STORE_B, oldest_request=now - timedelta(days=1), request_need=1)
    new = need(STORE_A, oldest_request=now, request_need=1)
    assert allocate([new, old], {PRODUCT: 16}) == {(STORE_B, PRODUCT): 16}


def test_transfer_tidak_menurunkan_toko_asal_di_bawah_target():
    source = need(STORE_B, recorded_qty=27, return_qty=2)
    assert plan_transfers([need(), source], {}, lambda a, b: True) == [(source, need(), 5)]
    assert plan_transfers([need(), source], {}, lambda a, b: False) == []
    elsewhere = need(STORE_B, recorded_qty=27, route_id=uuid.uuid4())
    assert plan_transfers([need(), elsewhere], {}, lambda a, b: True) == []


def test_agent_menyimpan_rencana_dari_tool(llm, run, proposals, execute):
    reasons = [{"task": "T1", "reason": "Stok nastar habis"}]
    fake = llm(
        ("get_store_inventory", {}),
        ("get_pending_requests", {}),
        ("get_warehouse_inventory", {"skus": ["KRP-01"]}),
        ("get_available_sales", {}),
        ("calculate_restock", {}),
        ("create_restock_proposal", {"summary": "Isi ulang dua toko", "reasons": reasons}),
    )
    result = run()
    assert (result["status"], result["error_code"]) == ("succeeded", None)
    assert result["summary"] == "Rute Utara: Isi ulang dua toko"
    assert [t["status"] for t in result["tools"]] == ["succeeded"] * 6
    assert len(fake.seen) == 6
    [proposal] = proposals()
    assert result["proposal_ids"] == [proposal["id"]]
    assert (proposal["status"], proposal["revision"]) == ("pending_approval", 1)
    units = {
        (t["destination_store"]["name"], i["product"]["sku"]): i["qty"]
        for t in proposal["tasks"]
        for i in t["items"]
    }
    assert units == {("Toko Anggrek", "KUE-01"): 10, ("Toko Melati", "KRP-01"): 16}
    assert proposal["tasks"][0]["reason"] == "Stok nastar habis"
    assert {f["type"] for f in result["findings"]} == {"low_stock"}
    assert execute("select count(*) from assignments") == 0
    assert execute("select sum(reserved) from warehouse_inventory") == 0


def test_rencana_sudah_ada_di_pesan_sehingga_cukup_satu_panggilan(llm, run, proposals, caplog):
    fake = llm(CREATE)
    with caplog.at_level("INFO", logger="stoq.agent"):
        assert run()["status"] == "succeeded"
    [[_, message]] = fake.seen
    _, _, plan = message.text.partition("Rencana resmi: ")
    sent = {(t["to"], i["sku"], i["qty"]) for t in json.loads(plan) for i in t["items"]}
    saved = {
        (t["destination_store"]["name"], i["product"]["sku"], i["qty"])
        for t in proposals()[0]["tasks"]
        for i in t["items"]
    }
    assert sent == saved == {("Toko Anggrek", "KUE-01", 10), ("Toko Melati", "KRP-01", 16)}
    [line] = [r.getMessage() for r in caplog.records if r.getMessage().startswith("token ")]
    assert "panggilan=1 input=100 cache_hit=60 cache_miss=40 output=10" in line


def test_token_run_gagal_tetap_dicatat(llm, run, caplog):
    llm(("calculate_restock", {}))
    with caplog.at_level("INFO", logger="stoq.agent"):
        assert run()["error_code"] == "MAX_STEPS_REACHED"
    assert "panggilan=10 input=1000" in caplog.text


def test_alasan_tugas_berisi_beberapa_barang(client, auth, llm, run, proposals, execute):
    items = [
        {"product_id": KRP1, "qty": 10},
        {"product_id": str(seed.stable_id("product", "SMB-01")), "qty": 3},
    ]
    key = {"Idempotency-Key": str(uuid.uuid4())}
    client.post("/requests", json={"items": items}, headers=auth(TOKO) | key)
    execute("update warehouse_inventory set on_hand = 6 where product_id = :p", p=KRP1)
    reasons = [{"task": "T2", "reason": "Alasan satu."}, {"task": "T2", "reason": "Alasan dua."}]
    llm(
        ("calculate_restock", {}),
        ("create_restock_proposal", {"summary": "Isi ulang", "reasons": reasons}),
    )
    tasks = run()["tools"][0]["result_summary"]["items"]
    assert tasks[0]["why"] == "Stok 0, target 10, jadi perlu 10."
    for text in (
        "Keripik Singkong Original: Stok 4, target 20, jadi perlu 16. "
        "Permintaan toko 10 sudah termasuk. Masih kurang 10.",
        "Sambal Bawang 150 g: Toko meminta 3. Stok 9, target 12.",
    ):
        assert text in tasks[1]["why"]
    assert proposals()[0]["tasks"][1]["reason"] == "Alasan satu. Alasan dua."


def test_llm_tidak_punya_tool_approval(llm, run):
    fake = llm(CREATE)
    run()
    assert not any("approve" in name or "execute" in name for name in fake.tools)


def test_klaim_llm_tanpa_menyimpan_dianggap_gagal(llm, run, proposals):
    llm("Rencana sudah saya buat!")
    result = run()
    assert (result["status"], result["error_code"]) == ("failed", "PROPOSAL_NOT_CREATED")
    assert proposals() == []


@pytest.mark.parametrize(
    ("step", "code"),
    [
        (TimeoutError("rahasia"), "LLM_TIMEOUT"),
        (RuntimeError("rahasia"), "AGENT_FAILED"),
        (("calculate_restock", {}), "MAX_STEPS_REACHED"),
    ],
)
def test_t11_llm_gagal_terkendali_dan_bisa_diulang(llm, run, proposals, step, code):
    llm(step)
    result = run()
    assert (result["status"], result["error_code"]) == ("failed", code)
    assert "rahasia" not in str(result)
    assert proposals() == []
    llm(CREATE)
    assert run()["status"] == "succeeded"


def test_tanpa_api_key(run):
    assert run()["error_code"] == "LLM_NOT_CONFIGURED"


def test_rencana_aktif_tidak_digandakan_dan_tidak_memanggil_llm(llm, run, proposals):
    llm(CREATE)
    run()
    fake = llm(CREATE)
    assert run()["status"] == "succeeded"
    assert (len(proposals()), fake.seen) == (1, [])


def test_semua_rute_dianalisis(llm, run, proposals, execute):
    llm(CREATE)
    result = run(None)
    assert result["status"] == "succeeded"
    assert len(result["proposal_ids"]) == len(proposals()) == 3
    planned = execute(
        """select sum(i.qty) from proposal_task_items i join products p on p.id = i.product_id
           where p.sku = 'KOP-01'"""
    )
    assert planned == 8  # stok gudang kopi hanya 8 untuk dua toko di rute berbeda


def test_transfer_dan_retur_masuk_rencana(client, auth, llm, run, proposals, execute):
    execute("update warehouse_inventory set on_hand = 10")
    execute(
        "update store_inventory set recorded_qty = 23 where store_id = :s and product_id = :p",
        s=seed.stable_id("store", "Toko Anggrek"),
        p=KRP1,
    )
    body = {"product_id": KRP1, "qty": 1, "reason": "unsold"}
    key = {"Idempotency-Key": str(uuid.uuid4())}
    client.post("/returns", json=body, headers=auth(TOKO) | key)
    llm(CREATE)
    result = run()
    kinds = [t["type"] for t in proposals()[0]["tasks"]]
    assert kinds == ["delivery", "delivery", "transfer", "return_pickup"]
    transfer = proposals()[0]["tasks"][2]
    assert transfer["source_store"]["name"] == "Toko Anggrek"
    assert [(i["desired_qty"], i["qty"], i["unmet_qty"]) for i in transfer["items"]] == [(6, 3, 3)]
    assert {f["type"] for f in result["findings"]} == {
        "low_stock",
        "redistribution",
        "return_ready",
    }


def test_t13_tanpa_stok_atau_sales_tidak_ada_rencana(llm, run, proposals, execute):
    fake = llm(CREATE)
    execute("update warehouse_inventory set on_hand = 0")
    result = run()
    assert result["status"] == "succeeded"
    assert result["findings"][0]["recommendation"] == "10 unit belum terpenuhi"
    assert (proposals(), fake.seen) == ([], [])


def test_t15_observasi_ditandai_provisional(client, auth, llm, run, proposals, execute):
    store = seed.stable_id("store", "Toko Anggrek")
    body = {"items": [{"product_id": KRP1, "actual_qty": 2}]}
    key = {"Idempotency-Key": str(uuid.uuid4())}
    client.post("/stock-reports", json=body, headers=auth("toko4@stoq.example") | key)
    llm(CREATE)
    run()
    [item] = [
        i
        for t in proposals()[0]["tasks"]
        if t["destination_store"]["id"] == str(store)
        for i in t["items"]
        if i["product"]["id"] == KRP1
    ]
    assert (item["qty"], item["evidence"]["is_provisional"]) == (18, True)
    assert item["evidence"]["recorded_qty"] == 9
    stock = "select recorded_qty from store_inventory where store_id = :s and product_id = :p"
    assert execute(stock, s=store, p=KRP1) == 9


def test_run_terputus_ditandai_gagal(client, auth, llm, run, execute, user_ids):
    execute(
        """insert into agent_runs (organization_id, route_id, trigger, status, created_at)
           select organization_id, :route, 'manual', 'running', now() - interval '1 hour'
           from users where id = :id""",
        route=UTARA,
        id=user_ids[SPV],
    )
    llm(CREATE)
    assert run()["status"] == "succeeded"
    assert execute("select error_code from agent_runs where status = 'failed'") == "INTERRUPTED"


def test_analisis_yang_masih_berjalan_tidak_digandakan(client, auth, execute, user_ids):
    existing = execute(
        """insert into agent_runs (organization_id, trigger, status)
           select organization_id, 'manual', 'running' from users where id = :id returning id""",
        id=user_ids[SPV],
    )
    response = client.post("/agent/runs", json={}, headers=auth(SPV))
    assert response.json()["id"] == str(existing)
    unknown = client.post("/agent/runs", json={"route_id": KRP1}, headers=auth(SPV))
    assert unknown.status_code == 404


@pytest.mark.parametrize("enabled", [False, True])
def test_analisis_otomatis_setelah_request(
    client, auth, llm, proposals, monkeypatch, execute, enabled
):
    monkeypatch.setattr(get_settings(), "agent_auto_run", enabled)
    llm(CREATE)
    body = {"items": [{"product_id": KRP1, "qty": 10}]}
    key = {"Idempotency-Key": str(uuid.uuid4())}
    request = client.post("/requests", json=body, headers=auth(TOKO) | key)
    assert request.status_code == 201
    assert execute("select count(*) from agent_runs where trigger = 'request'") == int(enabled)
    covered = [id_ for p in proposals() for id_ in p["request_ids"]]
    assert covered == ([request.json()["id"]] if enabled else [])


def test_server_start_tanpa_memuat_langgraph():
    """Di hosting gratis, LangGraph menambah belasan detik saat server bangun."""
    code = "import sys, app.main; print({'langgraph', 'langchain_core'} & set(sys.modules))"
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == "set()"
