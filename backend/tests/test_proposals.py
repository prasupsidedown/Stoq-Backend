import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest

from scripts import seed
from tests.fakes import CREATE

SPV, TOKO = "spv@stoq.example", "toko@stoq.example"
KRP1 = str(seed.stable_id("product", "KRP-01"))
MELATI = "Toko Melati"

pytestmark = pytest.mark.usefixtures("fresh")


@pytest.fixture
def send(client, auth):
    def post(proposal, action, email=SPV, **body):
        body = {"revision": proposal["revision"]} | body
        url = f"/proposals/{proposal['id']}/{action}"
        return client.post(url, json=body, headers=auth(email))

    return post


@pytest.fixture
def patch(client, auth):
    def request(proposal, *tasks, revision=None):
        body = {"revision": revision or proposal["revision"], "tasks": list(tasks)}
        return client.patch(f"/proposals/{proposal['id']}", json=body, headers=auth(SPV))

    return request


@pytest.fixture
def plan(client, auth, llm, run, proposals):
    """Rencana Rute Utara dari agent, dengan request 10 unit dari Toko Melati."""
    key = {"Idempotency-Key": str(uuid.uuid4())}
    body = {"items": [{"product_id": KRP1, "qty": 10}]}
    client.post("/requests", json=body, headers=auth(TOKO) | key)
    llm(CREATE)
    run()
    return proposals()[0]


@pytest.fixture
def counts(execute):
    def read():
        return (
            execute("select count(*) from assignments"),
            execute("select sum(reserved) from warehouse_inventory"),
            execute("select count(*) from stock_movements where event_type = 'reserve'"),
        )

    return read


def task_for(proposal, store=MELATI):
    return next(t for t in proposal["tasks"] if t["destination_store"]["name"] == store)


def items(*pairs):
    return [{"product_id": p, "qty": q} for p, q in pairs]


def test_approve_membuat_tugas_dan_reservasi(client, auth, plan, send, counts, execute):
    assert counts() == (0, 0, 0)
    response = send(plan, "approve")
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["approved_at"] is not None) == ("executed", True)
    assert all(t["assignment_id"] for t in body["tasks"])
    assert counts() == (2, 26, 2)
    [request] = client.get("/requests", headers=auth(TOKO)).json()
    assert (request["status"], request["items"][0]["allocated_qty"]) == ("approved", 10)
    ledger = """select count(*) from warehouse_inventory w where reserved <> (
        select coalesce(sum(reserved_delta), 0) from stock_movements m
        where m.location = 'warehouse' and m.product_id = w.product_id)"""
    assert execute(ledger) == 0


def test_t05_approve_berulang_dan_paralel_hanya_sekali(plan, send, counts):
    with ThreadPoolExecutor(6) as pool:
        responses = list(pool.map(lambda _: send(plan, "approve"), range(6)))
    assert {r.status_code for r in responses} == {200}
    assert send(plan, "approve").json() == responses[0].json()
    assert counts() == (2, 26, 2)


def test_t04_reject_tidak_membuat_tugas_dan_request_tetap_terbuka(
    client,
    auth,
    plan,
    send,
    counts,
    run,
):
    body = send(plan, "reject", note="Belum perlu").json()
    assert (body["status"], body["decision_note"]) == ("rejected", "Belum perlu")
    assert counts() == (0, 0, 0)
    assert client.get("/requests", headers=auth(TOKO)).json()[0]["status"] == "submitted"
    assert send(plan, "approve").json()["error"]["code"] == "INVALID_STATUS"
    assert len(run()["proposal_ids"]) == 1


def test_t06_stok_gudang_turun(client, auth, plan, send, patch, counts, execute):
    execute("update warehouse_inventory set on_hand = 8 where product_id = :p", p=KRP1)
    response = send(plan, "approve")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    url = f"/proposals/{plan['id']}"
    current = client.get(url, headers=auth(SPV)).json()
    assert (current["status"], current["failure_code"]) == ("needs_revision", "INSUFFICIENT_STOCK")
    assert send(plan, "approve").json()["error"]["code"] == "NEEDS_REVISION"
    assert counts() == (0, 0, 0)

    change = {"task_id": task_for(current)["id"], "items": items((KRP1, 8))}
    revised = patch(current, change).json()
    assert (revised["revision"], revised["status"]) == (2, "pending_approval")
    assert send(revised, "approve").status_code == 200
    assert counts() == (2, 18, 2)


def test_kebutuhan_toko_berubah_sebelum_approve(plan, send, counts, execute, proposals):
    assert plan["blockers"] == []
    execute(
        "update store_inventory set recorded_qty = 1 where store_id = :s and product_id = :p",
        s=seed.stable_id("store", MELATI),
        p=KRP1,
    )
    [current] = [p for p in proposals() if p["id"] == plan["id"]]
    [blocker] = current["blockers"]
    assert (current["status"], MELATI in blocker) == ("pending_approval", True)
    response = send(plan, "approve")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PROPOSAL_OUTDATED"
    assert response.json()["error"]["message"] == blocker
    assert counts() == (0, 0, 0)


def test_jadwal_lewat_dan_sales_nonaktif_diblokir(plan, send, counts, execute):
    execute(
        "update proposal_tasks set scheduled_start = now() - interval '2 days',"
        " scheduled_end = now() - interval '1 day'"
    )
    assert send(plan, "approve").json()["error"]["code"] == "INVALID_SCHEDULE"
    assert counts() == (0, 0, 0)


def test_t14_edit_lalu_approve(plan, send, patch, counts, execute, user_ids):
    task = task_for(plan)
    sales = str(user_ids["sales2@stoq.example"])
    change = {"task_id": task["id"], "items": items((KRP1, 12)), "sales_id": sales}
    revised = patch(plan, change).json()
    edited = task_for(revised)
    assert edited["sales"]["id"] == sales
    assert [(i["desired_qty"], i["qty"], i["unmet_qty"]) for i in edited["items"]] == [(16, 12, 4)]
    assert edited["reason"] == "Jumlah diubah oleh supervisor."
    for stale in (send(plan, "approve"), patch(plan, change)):
        assert stale.status_code == 409
        assert stale.json()["error"]["code"] == "STALE_VERSION"
    assert counts() == (0, 0, 0)
    assert send(revised, "approve").status_code == 200
    assert counts() == (2, 22, 2)
    assert execute("select count(*) from proposal_revisions") == 2


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"items": items((KRP1, 51))}, "INSUFFICIENT_STOCK"),
        ({"items": items((str(uuid.uuid4()), 1))}, "INVALID_PRODUCT"),
        ({"sales_id": str(uuid.uuid4())}, "INVALID_SALES"),
        ({"scheduled_end": "2020-01-01T10:00:00+07:00"}, "INVALID_SCHEDULE"),
        ({"task_id": str(uuid.uuid4()), "items": items((KRP1, 1))}, "INVALID_TASK"),
    ],
)
def test_edit_tidak_valid_tidak_mengubah_rencana(client, auth, plan, patch, change, code):
    response = patch(plan, {"task_id": task_for(plan)["id"]} | change)
    assert response.json()["error"]["code"] == code
    url = f"/proposals/{plan['id']}"
    assert client.get(url, headers=auth(SPV)).json() == plan


def revise(*changes, base="current"):
    return ("submit_revision", {"base": base, "changes": list(changes), "summary": "Direvisi"})


def test_agent_merevisi_sesuai_catatan(client, auth, plan, send, llm, counts):
    number = plan["tasks"].index(task_for(plan)) + 1
    fake = llm(
        ("get_current_plan", {}),
        revise(
            {
                "task": f"T{number}",
                "items": [{"sku": "KRP-01", "qty": 10}],
                "start": "2099-01-02 10:00",
                "end": "2099-01-02T12:00+07:00",
                "reason": "Dikurangi menjadi 10",
            }
        ),
    )
    response = send(plan, "request-revision", note="Kurangi jadi 10")
    assert response.json()["status"] == "needs_revision"
    assert "Kurangi jadi 10" in fake.seen[0][-1].content
    current = client.get(f"/proposals/{plan['id']}", headers=auth(SPV)).json()
    assert (current["revision"], current["status"]) == (2, "pending_approval")
    task = task_for(current)
    assert (task["total_units"], task["reason"]) == (10, "Dikurangi menjadi 10")
    start = datetime.fromisoformat(task["scheduled_start"])
    assert start == datetime(2099, 1, 2, 3, tzinfo=UTC)
    last = client.get("/agent/runs", headers=auth(SPV)).json()[0]
    assert (last["trigger"], last["proposal_ids"]) == ("revision", [plan["id"]])
    assert counts() == (0, 0, 0)
    assert send(plan, "approve").json()["error"]["code"] == "STALE_VERSION"
    assert send(current, "approve").status_code == 200


def test_agent_membatalkan_tugas_dan_hitung_ulang(
    client,
    auth,
    plan,
    send,
    llm,
    proposals,
):
    llm(revise({"task": "T1", "remove": True, "reason": "Dibatalkan"}))
    send(plan, "request-revision", note="Batalkan tugas pertama")
    assert len(proposals()[0]["tasks"]) == 1
    llm(revise(base="recalculated"))
    send(proposals()[0], "request-revision", note="Hitung ulang")
    assert (proposals()[0]["revision"], len(proposals()[0]["tasks"])) == (3, 2)


def test_revisi_melebihi_stok_ditolak_backend(plan, send, llm, proposals, execute):
    number = plan["tasks"].index(task_for(plan)) + 1
    change = {"task": f"T{number}", "items": [{"sku": "KRP-01", "qty": 999}], "reason": "x"}
    llm(revise(change), "Stok gudang tidak cukup.")
    send(plan, "request-revision", note="Kirim 999")
    [current] = proposals()
    assert (current["revision"], current["status"]) == (1, "needs_revision")
    error = "select error_code from agent_runs where trigger = 'revision'"
    assert execute(error) == "REVISION_NOT_CREATED"
    assert execute("select error_code from tool_logs where status = 'failed'") == (
        "INSUFFICIENT_STOCK"
    )


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"start": "besok siang"}, "INVALID_SCHEDULE"),
        ({"items": [{"sku": "KRP-01", "qty": -5}]}, "INVALID_QUANTITY"),
        ({"items": [{"sku": "XXX", "qty": 1}]}, "INVALID_PRODUCT"),
        ({"sales": "Siapa"}, "INVALID_SALES"),
        ({"task": "T9"}, "INVALID_TASK"),
    ],
)
def test_agent_bisa_memperbaiki_argumen_yang_salah(
    plan, send, llm, proposals, execute, change, code
):
    valid = {"task": "T1", "reason": "x", "start": "2099-01-02 10:00", "end": "2099-01-02 12:00"}
    llm(revise(valid | change), revise(valid))
    send(plan, "request-revision", note="Ubah jadwal")
    assert (proposals()[0]["revision"], proposals()[0]["status"]) == (2, "pending_approval")
    assert execute("select error_code from tool_logs where status = 'failed'") == code


def test_transfer_dan_retur_dieksekusi_tanpa_reservasi_gudang(
    client,
    auth,
    llm,
    run,
    proposals,
    send,
    counts,
    execute,
):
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
    run()
    assert send(proposals()[0], "approve").status_code == 200
    assert counts() == (4, 20, 2)
    assert client.get("/returns", headers=auth(TOKO)).json()[0]["status"] == "scheduled"
    # Barang yang sudah ditugaskan dihitung sebagai stok masuk, jadi tidak direncanakan lagi.
    assert run()["findings"] == []


def test_audit_mencatat_aktor(client, auth, plan, send):
    send(plan, "approve")
    rows = client.get("/activities", headers=auth(SPV)).json()
    events = [(r["event_type"], r["actor_type"]) for r in rows if r["entity_type"] == "proposal"]
    assert events == [("approved", "user"), ("proposed", "agent")]
    mine = client.get("/activities", headers=auth("sales@stoq.example")).json()
    assert {r["title"] for r in mine} == {"Tugas baru"}


def test_filter_status_dan_rencana_tidak_dikenal(client, auth, plan):
    def fetch(**params):
        return client.get("/proposals", headers=auth(SPV), params=params).json()

    assert (len(fetch(status="pending_approval")), fetch(status="executed")) == (1, [])
    assert client.get(f"/proposals/{uuid.uuid4()}", headers=auth(SPV)).status_code == 404
