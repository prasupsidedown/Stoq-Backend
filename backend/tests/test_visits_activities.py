import uuid
from datetime import UTC, datetime, timedelta

import pytest

from scripts import seed

MELATI = str(seed.stable_id("store", "Toko Melati"))
KENANGA = str(seed.stable_id("store", "Toko Kenanga"))
KRP1 = str(seed.stable_id("product", "KRP-01"))
TOKO, SALES, SALES2 = "toko@stoq.example", "sales@stoq.example", "sales2@stoq.example"
SPV = "spv@stoq.example"

pytestmark = pytest.mark.usefixtures("fresh")


@pytest.fixture
def visit(client, auth):
    def post(email=SALES, key=None, **extra):
        body = {
            "store_id": MELATI,
            "visited_at": "2026-12-22T10:30:00+07:00",
            "result": "Bertemu penanggung jawab toko",
        } | extra
        headers = auth(email) | {"Idempotency-Key": str(key or uuid.uuid4())}
        return client.post("/visits", json=body, headers=headers)

    return post


def get(client, auth, path, email, **params):
    response = client.get(path, headers=auth(email), params=params)
    assert response.status_code == 200
    return response.json()


def test_kunjungan_tersimpan_dan_terlihat_sesuai_role(client, auth, visit):
    response = visit(note="Minta tambahan rak")
    assert response.status_code == 201
    body = response.json()
    assert (body["store"]["name"], body["note"]) == ("Toko Melati", "Minta tambahan rak")
    assert datetime.fromisoformat(body["visited_at"]) == datetime(2026, 12, 22, 3, 30, tzinfo=UTC)
    assert get(client, auth, "/visits", SALES) == get(client, auth, "/visits", SPV) == [body]
    assert get(client, auth, "/visits", SALES2) == []


def test_kunjungan_dikirim_ulang_tidak_menggandakan(client, auth, visit):
    key = uuid.uuid4()
    assert visit(key=key).json() == visit(key=key).json()
    assert visit(key=key, result="Tutup").status_code == 409
    assert len(get(client, auth, "/visits", SALES)) == 1
    assert len(get(client, auth, "/activities", SALES)) == 1


def test_kunjungan_tidak_valid_ditolak(visit):
    assert visit(store_id=KENANGA).status_code == 404
    future = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    for value in (future, "2026-12-22T10:30:00", "kemarin"):
        assert visit(visited_at=value).status_code == 422
    assert visit(result=" ").status_code == 422


def test_riwayat_aktivitas_per_role(client, auth, visit):
    visit()
    visit(email=SALES2)
    headers = auth(TOKO) | {"Idempotency-Key": str(uuid.uuid4())}
    body = {"items": [{"product_id": KRP1, "qty": 10}]}
    request = client.post("/requests", json=body, headers=headers).json()

    latest, *_ = everything = get(client, auth, "/activities", SPV)
    assert len(everything) == 3
    assert (latest["code"], latest["entity_id"]) == (request["code"], request["id"])
    assert (latest["title"], latest["description"]) == (
        "Permintaan barang",
        "Toko Melati · 10 unit",
    )
    assert latest["actor"]["role"] == "store"

    mine = get(client, auth, "/activities", SALES)
    assert [(a["title"], a["actor"]["name"]) for a in mine] == [("Kunjungan toko", "Sales Demo 1")]
    assert len(get(client, auth, "/activities", SPV, entity_type="visit")) == 2


def test_riwayat_aktivitas_bertahap(client, auth, visit):
    for _ in range(3):
        visit()
    first = get(client, auth, "/activities", SALES, limit=2)
    rest = get(client, auth, "/activities", SALES, limit=2, before=first[-1]["id"])
    assert [len(first), len(rest)] == [2, 1]
    assert rest[0]["id"] < first[-1]["id"]


def test_tugas_dari_pihak_lain_masuk_riwayat_sales_terkait(client, auth, execute, user_ids):
    execute(
        """insert into audit_logs (organization_id, entity_type, entity_id, event_type, code,
             title, description, actor_type, sales_id)
           select organization_id, 'assignment', gen_random_uuid(), 'assigned', 'KIR-001',
             'Penugasan AI Agent', 'Toko Melati', 'agent', id from users where id = :id""",
        id=user_ids[SALES],
    )
    assert get(client, auth, "/activities", SALES)[0]["actor"] is None
    assert get(client, auth, "/activities", SALES2) == []
