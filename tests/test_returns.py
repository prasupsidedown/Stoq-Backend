import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from scripts import seed

KRP1 = str(seed.stable_id("product", "KRP-01"))  # stok Toko Melati: 4
TOKO, TOKO2, SPV = "toko@stoq.example", "toko2@stoq.example", "spv@stoq.example"

pytestmark = pytest.mark.usefixtures("fresh")


@pytest.fixture
def send(client, auth):
    def post(qty=2, email=TOKO, key=None, **extra):
        body = {"product_id": KRP1, "qty": qty, "reason": "damaged_packaging"} | extra
        headers = auth(email) | {"Idempotency-Key": str(key or uuid.uuid4())}
        return client.post("/returns", json=body, headers=headers)

    return post


def fetch(client, auth, email=TOKO, **params):
    return client.get("/returns", headers=auth(email), params=params).json()


def test_retur_tersimpan_tanpa_mengurangi_stok(client, auth, send, execute):
    before = execute("select sum(recorded_qty) from store_inventory")
    response = send()
    assert response.status_code == 201
    body = response.json()
    assert body["code"].startswith("RET-")
    assert (body["status"], body["qty"], body["store"]["name"]) == ("submitted", 2, "Toko Melati")
    assert execute("select sum(recorded_qty) from store_inventory") == before
    assert fetch(client, auth) == fetch(client, auth, SPV) == [body]
    assert fetch(client, auth, TOKO2) == []


def test_jumlah_retur_dibatasi_stok_dan_retur_terbuka(send):
    assert send(5).json()["error"]["details"] == {"available_qty": 4}
    assert send(3).status_code == 201
    response = send(2)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "RETURN_EXCEEDS_STOCK"
    assert response.json()["error"]["details"] == {"available_qty": 1}


def test_retur_paralel_tidak_melebihi_stok(client, auth, send):
    with ThreadPoolExecutor(6) as pool:
        codes = [r.status_code for r in pool.map(lambda _: send(1), range(6))]
    assert sorted(codes) == [201] * 4 + [422] * 2
    assert sum(row["qty"] for row in fetch(client, auth)) == 4


def test_kirim_ulang_aman_walau_stok_sudah_habis_dipesan(client, auth, send):
    key = uuid.uuid4()
    first = send(4, key=key)
    assert send(4, key=key).json() == first.json()
    assert send(3, key=key).json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert len(fetch(client, auth)) == 1


def test_alasan_lain_wajib_dijelaskan(send):
    assert send(reason="other").status_code == 422
    assert send(reason="other", reason_note="Salah kirim").status_code == 201
    assert send(reason="bosan").status_code == 422


def test_retur_dari_pengiriman_dibatasi_jumlah_diterima(send, execute, make_assignment):
    assignment = make_assignment(status="received", qty=3)
    execute("update assignment_items set shipped_qty = 3, received_qty = 2")
    source = {"assignment_id": str(assignment)}
    assert send(3, **source).json()["error"]["details"] == {"available_qty": 2}
    assert send(2, **source).json()["assignment_id"] == str(assignment)
    assert send(1, **source).json()["error"]["details"] == {"available_qty": 0}


def test_pengiriman_asal_yang_tidak_sah_ditolak(send, execute, make_assignment):
    on_the_way = str(make_assignment(status="shipped", qty=1))
    for assignment in (on_the_way, str(uuid.uuid4())):
        response = send(1, assignment_id=assignment)
        assert response.json()["error"]["code"] == "INVALID_DELIVERY"
    execute("update assignment_items set shipped_qty = 1, received_qty = 1")
    execute("update assignments set status = 'received'")
    other_store = send(1, email=TOKO2, assignment_id=on_the_way)
    assert other_store.json()["error"]["code"] == "INVALID_DELIVERY"


def test_status_retur_mengikuti_rencana_dan_penjemputan(
    client, auth, send, execute, make_task, make_assignment
):
    return_id = send(4).json()["id"]

    def current():
        return fetch(client, auth)[0]["status"]

    make_task(return_id=return_id)
    assert current() == "planned"
    execute("delete from proposals")
    assert current() == "submitted"
    make_assignment(status="assigned", return_id=return_id)
    assert current() == "scheduled"
    execute("update assignments set status = 'failed'")
    assert current() == "submitted"
    assert send(1).status_code == 422
    execute("update assignments set status = 'picked_up'")
    assert current() == "picked_up"
    assert send(1).status_code == 201
    assert len(fetch(client, auth, status="picked_up")) == 1
