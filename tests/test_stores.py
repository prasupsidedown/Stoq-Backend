import pytest

from scripts import seed

MELATI = str(seed.stable_id("store", "Toko Melati"))  # toko@, sales@, sales2@
KENANGA = str(seed.stable_id("store", "Toko Kenanga"))  # toko2@, sales2@, sales3@
KRP1 = str(seed.stable_id("product", "KRP-01"))

pytestmark = pytest.mark.usefixtures("fresh")


@pytest.mark.parametrize(("name", "total"), [("toko", 1), ("sales", 7), ("spv", 10)])
def test_daftar_toko_sesuai_kepemilikan(client, auth, name, total):
    stores = client.get("/stores", headers=auth(f"{name}@stoq.example")).json()
    assert len(stores) == total
    assert MELATI in {store["id"] for store in stores}


def test_stok_toko_menandai_stok_rendah(client, auth):
    body = client.get(f"/stores/{MELATI}/inventory", headers=auth("toko@stoq.example")).json()
    assert body["store"]["name"] == "Toko Melati"
    assert (body["total_products"], body["low_stock_count"]) == (5, 1)
    assert body["total_units"] == sum(seed.STOCK[0])
    assert body["store"]["route"]["name"] == seed.ROUTES[0]
    item = next(item for item in body["items"] if item["product"]["id"] == KRP1)
    assert (item["recorded_qty"], item["reorder_point"], item["target_stock"]) == (4, 5, 20)
    assert item["stock_status"] == "low"
    assert item["latest_observation"] is None


def test_stok_nol_berstatus_empty(client, auth):
    anggrek = seed.stable_id("store", "Toko Anggrek")
    body = client.get(f"/stores/{anggrek}/inventory", headers=auth("spv@stoq.example")).json()
    assert [i["product"]["sku"] for i in body["items"] if i["stock_status"] == "empty"] == [
        "KUE-01"
    ]


def test_stok_toko_lain_ditolak(client, auth):
    for email in ("toko@stoq.example", "sales@stoq.example"):
        response = client.get(f"/stores/{KENANGA}/inventory", headers=auth(email))
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "NOT_FOUND"


def test_toko_organisasi_lain_tidak_terlihat_supervisor(client, auth, execute):
    org = execute("insert into organizations (name) values ('Lain') returning id")
    store = execute(
        "insert into stores (organization_id, name, address) values (:org, 'X', 'Y') returning id",
        org=org,
    )
    try:
        spv = auth("spv@stoq.example")
        assert client.get(f"/stores/{store}/inventory", headers=spv).status_code == 404
        assert str(store) not in client.get("/stores", headers=spv).text
    finally:
        execute("delete from stores where id = :id", id=store)
        execute("delete from organizations where id = :id", id=org)


def test_pilihan_sales_diurutkan_dari_beban_teringan(client, auth, user_ids, make_assignment):
    make_assignment(status="assigned", sales="sales@stoq.example")
    sales = client.get(f"/stores/{MELATI}/sales", headers=auth("spv@stoq.example")).json()
    assert [(s["id"], s["active_assignments"]) for s in sales] == [
        (str(user_ids["sales2@stoq.example"]), 0),
        (str(user_ids["sales@stoq.example"]), 1),
    ]
