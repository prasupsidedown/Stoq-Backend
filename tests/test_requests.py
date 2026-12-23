import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.modules.requests.service import derive_status
from scripts import seed

MELATI = str(seed.stable_id("store", "Toko Melati"))
KENANGA = str(seed.stable_id("store", "Toko Kenanga"))
KRP1 = str(seed.stable_id("product", "KRP-01"))
SMB1 = str(seed.stable_id("product", "SMB-01"))
TOKO, TOKO2, SPV = "toko@stoq.example", "toko2@stoq.example", "spv@stoq.example"

pytestmark = pytest.mark.usefixtures("fresh")


@pytest.fixture
def send(client, auth):
    def post(items=((KRP1, 10),), email=TOKO, key=None, **extra):
        body = {"items": [{"product_id": p, "qty": q} for p, q in items]} | extra
        headers = auth(email) | {"Idempotency-Key": str(key or uuid.uuid4())}
        return client.post("/requests", json=body, headers=headers)

    return post


def fetch(client, auth, email=TOKO, **params):
    return client.get("/requests", headers=auth(email), params=params).json()


def test_request_multi_item_tersimpan(client, auth, send):
    response = send([(KRP1, 10), (SMB1, 3)], note="  Untuk akhir pekan ")
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "submitted"
    assert body["is_partial"] is False
    assert body["note"] == "Untuk akhir pekan"
    assert {i["product"]["id"]: i["requested_qty"] for i in body["items"]} == {KRP1: 10, SMB1: 3}
    assert fetch(client, auth) == [body] == fetch(client, auth, SPV)


def test_kirim_ulang_tidak_menggandakan(client, auth, send):
    key = uuid.uuid4()
    first, second = send(key=key), send(key=key)
    assert first.json() == second.json()
    assert len(fetch(client, auth)) == 1


def test_kirim_paralel_tidak_menggandakan(client, auth, send):
    key = uuid.uuid4()
    with ThreadPoolExecutor(8) as pool:
        responses = list(pool.map(lambda _: send(key=key), range(8)))
    assert {r.status_code for r in responses} == {201}
    assert len({r.json()["id"] for r in responses}) == 1
    assert len(fetch(client, auth)) == 1


def test_key_sama_dengan_isi_berbeda_ditolak(client, auth, send):
    key = uuid.uuid4()
    send(key=key)
    response = send([(KRP1, 99)], key=key)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert fetch(client, auth)[0]["items"][0]["requested_qty"] == 10


def test_key_sama_dari_toko_lain_tidak_bentrok(send):
    key = uuid.uuid4()
    assert send(key=key).json()["id"] != send(key=key, email=TOKO2).json()["id"]


def test_produk_tidak_dikenal_ditolak(client, auth, send):
    unknown = str(uuid.uuid4())
    response = send([(KRP1, 1), (unknown, 1)])
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_PRODUCT"
    assert response.json()["error"]["details"] == {"product_ids": [unknown]}
    assert fetch(client, auth) == []


@pytest.mark.parametrize("note", ["", "   ", "x" * 501, "a\x00b"])
def test_catatan_tidak_valid_ditolak(send, note):
    assert send(note=note).status_code == 422


def test_catatan_berisi_sql_disimpan_apa_adanya(send):
    note = "'); drop table requests; --"
    assert send(note=note).json()["note"] == note


def test_request_toko_lain_tidak_terlihat(client, auth, send):
    send()
    assert fetch(client, auth, TOKO2) == []
    assert fetch(client, auth, TOKO2, store_id=MELATI) == []
    assert len(fetch(client, auth, SPV, store_id=MELATI)) == 1
    assert fetch(client, auth, SPV, store_id=KENANGA) == []


def test_status_mengikuti_kejadian_backend(client, auth, send, execute, make_assignment):
    request = send([(KRP1, 10)]).json()
    proposal = execute(
        "insert into proposals (store_id) values (:store) returning id", store=MELATI
    )
    execute(
        """insert into proposal_revisions (proposal_id, revision, created_by_type, snapshot)
           values (:id, 1, 'agent',
                   jsonb_build_object('request_ids', jsonb_build_array(cast(:req as text))))""",
        id=proposal,
        req=request["id"],
    )

    def current():
        row = fetch(client, auth)[0]
        item = row["items"][0]
        return row["status"], row["is_partial"], item["allocated_qty"], item["received_qty"]

    assert current() == ("planned", False, 0, 0)
    execute("delete from proposals where id = :id", id=proposal)
    assert current() == ("submitted", False, 0, 0)

    assignment = make_assignment(status="assigned", qty=6, request_id=request["id"])
    assert current() == ("approved", True, 6, 0)
    execute("update assignment_items set shipped_qty = planned_qty")
    execute("update assignments set status = 'shipped' where id = :id", id=assignment)
    assert current() == ("shipped", True, 6, 0)
    execute("update assignment_items set received_qty = 5")
    execute(
        "update assignments set status = 'received_with_discrepancy' where id = :id", id=assignment
    )
    assert current() == ("received", True, 6, 5)
    execute("update assignments set status = 'failed' where id = :id", id=assignment)
    assert current() == ("submitted", False, 0, 0)


def test_penerimaan_kurang_dibagi_ke_request_terlama(client, auth, send, execute, make_assignment):
    old, new = send([(KRP1, 10)]).json(), send([(KRP1, 6)]).json()
    make_assignment(status="assigned", qty=16, request_id=old["id"], allocated=10)
    execute(
        """insert into request_allocations
           select ri.id, ai.id, 6 from request_items ri, assignment_items ai
           where ri.request_id = :id""",
        id=new["id"],
    )
    execute("update assignment_items set shipped_qty = 16, received_qty = 14")
    execute("update assignments set status = 'received_with_discrepancy'")
    received = {r["id"]: r["items"][0]["received_qty"] for r in fetch(client, auth)}
    assert received == {old["id"]: 10, new["id"]: 4}


def test_filter_status(client, auth, send):
    send()
    assert len(fetch(client, auth, status="submitted")) == 1
    assert fetch(client, auth, status="received") == []


def test_supervisor_menolak_request(client, auth, send, execute):
    request = send().json()
    url = f"/requests/{request['id']}/reject"
    body = client.post(url, json={"reason": "Stok habis"}, headers=auth(SPV)).json()
    assert (body["status"], body["rejection_reason"]) == ("rejected", "Stok habis")
    assert fetch(client, auth)[0]["status"] == "rejected"
    audit = "select count(*) from audit_logs where entity_id = :id and event_type = 'rejected'"
    assert execute(audit, id=request["id"]) == 1

    again = client.post(url, json={"reason": "Lagi"}, headers=auth(SPV))
    assert again.status_code == 409
    assert execute(audit, id=request["id"]) == 1


def test_request_yang_sudah_ditugaskan_tidak_bisa_ditolak(client, auth, send, make_assignment):
    request = send().json()
    make_assignment(status="assigned", qty=10, request_id=request["id"])
    response = client.post(
        f"/requests/{request['id']}/reject", json={"reason": "x"}, headers=auth(SPV)
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "REQUEST_ALREADY_PROCESSED"


def test_toko_tidak_bisa_menolak_atau_menyetujui_request(client, auth, send):
    request = send().json()
    response = client.post(
        f"/requests/{request['id']}/reject", json={"reason": "x"}, headers=auth(TOKO)
    )
    assert response.status_code == 403


@pytest.mark.parametrize(
    ("rejected", "planned", "statuses", "expected"),
    [
        (True, True, set(), "rejected"),
        (False, True, {"received", "assigned"}, "approved"),
        (False, False, {"received", "shipped"}, "shipped"),
        (False, True, {"received"}, "received"),
    ],
)
def test_prioritas_status(rejected, planned, statuses, expected):
    assert derive_status(rejected, planned, statuses) == expected
