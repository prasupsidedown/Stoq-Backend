import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from scripts import seed

MELATI = str(seed.stable_id("store", "Toko Melati"))
KENANGA = str(seed.stable_id("store", "Toko Kenanga"))
KRP1 = str(seed.stable_id("product", "KRP-01"))
TOKO, SALES, SPV = "toko@stoq.example", "sales@stoq.example", "spv@stoq.example"

pytestmark = pytest.mark.usefixtures("fresh")


@pytest.fixture
def send(client, auth):
    def post(qty=2, email=TOKO, store=MELATI, key=None, product=KRP1, **extra):
        body = {"store_id": store, "items": [{"product_id": product, "actual_qty": qty}]} | extra
        headers = auth(email) | {"Idempotency-Key": str(key or uuid.uuid4())}
        return client.post("/stock-reports", json=body, headers=headers)

    return post


def fetch(client, auth, email, **params):
    return client.get("/stock-reports", headers=auth(email), params=params).json()


@pytest.fixture
def stock(client, auth):
    def get():
        body = client.get(f"/stores/{MELATI}/inventory", headers=auth(TOKO)).json()
        return next(item for item in body["items"] if item["product"]["id"] == KRP1)

    return get


@pytest.mark.parametrize(("email", "source"), [(TOKO, "store"), (SALES, "sales")])
def test_laporan_tersimpan_tanpa_mengubah_stok(client, auth, send, stock, user_ids, email, source):
    response = send(2, email=email, note="Dihitung ulang")
    assert response.status_code == 201
    body = response.json()
    assert (body["source"], body["status"]) == (source, "pending")
    assert body["reporter"]["id"] == str(user_ids[email])
    assert body["observed_at"]
    item = body["items"][0]
    assert (item["actual_qty"], item["recorded_qty"], item["difference"]) == (2, 4, -2)

    after = stock()
    assert after["recorded_qty"] == 4
    assert after["latest_observation"] | {"observed_at": None} == {
        "report_id": body["id"],
        "actual_qty": 2,
        "source": source,
        "observed_at": None,
        "is_stale": False,
    }
    assert fetch(client, auth, SPV, status="pending") == [body]


def test_stok_nol_boleh_negatif_ditolak(send):
    assert send(0).status_code == 201
    for qty in (-1, 1.5, "3", None):
        assert send(qty).status_code == 422


def test_observasi_terbaru_yang_ditampilkan(send, stock):
    send(3)
    send(1, email=SALES)
    assert stock()["latest_observation"]["actual_qty"] == 1


def test_observasi_usang_setelah_stok_berubah(send, stock, execute):
    send(3)
    execute("update store_inventory set version = version + 1 where store_id = :id", id=MELATI)
    assert stock()["latest_observation"]["is_stale"] is True


def test_laporan_yang_sudah_direview_bukan_observasi_pending(send, stock, execute):
    send(3)
    execute("update stock_reports set status = 'revision_requested'")
    assert stock()["latest_observation"] is None


def test_laporan_toko_lain_ditolak(client, auth, send):
    for email in (TOKO, SALES):
        assert send(email=email, store=KENANGA).status_code == 404
    assert fetch(client, auth, SPV) == []


def test_produk_tidak_dikenal_ditolak(send):
    response = send(product=str(uuid.uuid4()))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_PRODUCT"


def test_kirim_paralel_tidak_menggandakan(client, auth, send):
    key = uuid.uuid4()
    with ThreadPoolExecutor(8) as pool:
        responses = list(pool.map(lambda _: send(key=key), range(8)))
    assert {r.status_code for r in responses} == {201}
    assert len(fetch(client, auth, SPV)) == 1
    assert send(9, key=key).status_code == 409


def test_visibilitas_laporan_per_role(client, auth, send):
    from_store, from_sales = send().json()["id"], send(email=SALES).json()["id"]

    def visible(email):
        return {report["id"] for report in fetch(client, auth, email)}

    assert visible(SPV) == visible(TOKO) == {from_store, from_sales}
    assert visible(SALES) == {from_sales}
    assert visible("sales2@stoq.example") == visible("toko2@stoq.example") == set()


def test_sales_melaporkan_stok_bawaan(client, auth, send):
    carried = client.get("/sales/me/inventory", headers=auth(SALES)).json()
    assert carried["total_units"] == sum(seed.CARRIED[0])
    body = send(5, email=SALES, store=None).json()
    assert (body["store"], body["source"]) == (None, "sales")
    assert body["items"][0]["recorded_qty"] == seed.CARRIED[0][0]
    assert client.get("/sales/me/inventory", headers=auth(SALES)).json() == carried

    assert fetch(client, auth, SALES) == fetch(client, auth, SPV) == [body]
    for email in (TOKO, "sales2@stoq.example"):
        assert fetch(client, auth, email) == []


def test_toko_tanpa_store_id_melaporkan_tokonya_sendiri(send):
    assert send(store=None).json()["store"]["id"] == MELATI


JPEG, PNG = b"\xff\xd8\xff" + b"a" * 10, b"\x89PNG\r\n\x1a\n" + b"b" * 10


@pytest.fixture
def photo(client, auth, send):
    """photo("PUT", isi) untuk mengunggah, photo("GET") untuk mengunduh foto laporan sales."""
    report = send(email=SALES).json()["id"]

    def call(method, content=None, position=1, email=SALES):
        url = f"/stock-reports/{report}/photos/{position}"
        return client.request(method, url, content=content, headers=auth(email))

    return call


def test_foto_disimpan_dan_bisa_diganti(client, auth, photo):
    assert photo("PUT", JPEG).json()["photos"] == [{"position": 1, "content_type": "image/jpeg"}]
    assert len(photo("PUT", PNG, position=3).json()["photos"]) == 2
    replaced = photo("PUT", PNG).json()["photos"]
    assert [p["content_type"] for p in replaced] == ["image/png", "image/png"]
    for email in (SALES, SPV, TOKO):
        response = photo("GET", email=email)
        assert response.content == PNG
        assert response.headers["content-type"] == "image/png"
        assert response.headers["x-content-type-options"] == "nosniff"


def test_foto_hanya_untuk_yang_berhak(photo):
    photo("PUT", JPEG)
    assert photo("PUT", PNG, email=TOKO).status_code == 404
    for email in ("toko2@stoq.example", "sales2@stoq.example"):
        assert photo("GET", email=email).status_code == 404
    assert photo("GET", position=2).status_code == 404


@pytest.mark.parametrize(
    ("content", "status"),
    [(b"", 415), (b"<svg onload=alert(1)>", 415), (JPEG + b"a" * 2 * 1024 * 1024, 413)],
)
def test_foto_tidak_valid_ditolak(photo, content, status):
    assert photo("PUT", content).status_code == status


def test_foto_keempat_dan_setelah_ditinjau_ditolak(photo, execute):
    assert photo("PUT", JPEG, position=4).status_code == 422
    execute("update stock_reports set status = 'validated'")
    assert photo("PUT", JPEG).status_code == 409


@pytest.fixture
def review(client, auth):
    def post(report, decision="validate", **body):
        url = f"/stock-reports/{report['id']}/review"
        return client.post(url, json={"decision": decision} | body, headers=auth(SPV))

    return post


def test_t09_validasi_mengubah_stok_tepat_sekali(send, stock, review, execute):
    report = send(2).json()
    with ThreadPoolExecutor(6) as pool:
        responses = list(pool.map(lambda _: review(report), range(6)))
    assert {r.status_code for r in responses} == {200}
    body = responses[0].json()
    assert (body["status"], body["reviewed_at"] is None) == ("validated", False)
    assert (stock()["recorded_qty"], stock()["latest_observation"]) == (2, None)
    ledger = "select sum(on_hand_delta) from stock_movements where event_type = 'report_validated'"
    assert execute(ledger) == -2
    assert execute("select count(*) from audit_logs where event_type = 'validated'") == 1
    changed = review(report, "request_revision", note="Salah")
    assert changed.json()["error"]["code"] == "REPORT_ALREADY_REVIEWED"


def test_t09_minta_perbaikan_tidak_mengubah_stok(client, auth, send, stock, review):
    report = send(2, email=SALES).json()
    body = review(report, "request_revision", note="Foto buram").json()
    assert (body["status"], body["review_note"]) == ("revision_requested", "Foto buram")
    assert stock()["recorded_qty"] == 4
    assert review(report, "request_revision", note="Foto buram").json() == body
    # Pelapor melihatnya di Riwayat Aktivitas.
    [latest, _] = client.get("/activities", headers=auth(SALES)).json()
    assert latest["title"] == "Perbaikan laporan diminta"


def test_t10_laporan_usang_diblokir(client, auth, send, stock, review):
    first, second = send(2).json(), send(3).json()
    assert review(second).status_code == 200
    stale = review(first)
    assert (stale.status_code, stale.json()["error"]["code"]) == (409, "STALE_VERSION")
    assert stock()["recorded_qty"] == 3
    # Tetap di antrean, jadi supervisor bisa meminta hitung ulang.
    assert [r["id"] for r in fetch(client, auth, SPV, status="pending")] == [first["id"]]
    assert review(first, "request_revision", note="Hitung ulang").status_code == 200


def test_validasi_stok_bawaan_sales(client, auth, send, review):
    review(send(5, email=SALES, store=None).json())
    carried = client.get("/sales/me/inventory", headers=auth(SALES)).json()
    assert carried["total_units"] == sum(seed.CARRIED[0]) - 1


def test_review_laporan_tidak_dikenal(review):
    assert review({"id": uuid.uuid4()}).status_code == 404
