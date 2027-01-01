import uuid

import pytest

from scripts import seed

SPV, TOKO, SALES = "spv@stoq.example", "toko@stoq.example", "sales@stoq.example"
KRP1 = str(seed.stable_id("product", "KRP-01"))
MELATI = str(seed.stable_id("store", "Toko Melati"))
WAREHOUSE_UNITS = sum(product[-1] for product in seed.PRODUCTS)
STORE_UNITS = sum(map(sum, seed.STOCK))
CARRIED_UNITS = sum(map(sum, seed.CARRIED))
LOW = sum(
    qty <= product[3] for row in seed.STOCK for qty, product in zip(row, seed.PRODUCTS, strict=True)
)

pytestmark = pytest.mark.usefixtures("fresh")


@pytest.fixture
def get(client, auth):
    def fetch(path, email=SPV):
        response = client.get(path, headers=auth(email))
        assert response.status_code == 200, response.text
        return response.json()

    return fetch


@pytest.fixture
def post(client, auth):
    def send(path, email=TOKO, **body):
        headers = auth(email) | {"Idempotency-Key": str(uuid.uuid4())}
        response = client.post(path, json=body, headers=headers)
        assert response.status_code == 201, response.text
        return response.json()

    return send


@pytest.fixture
def today_noon(execute):
    """Pindahkan semua tugas ke tengah hari ini WIB, supaya test tidak bergantung jam."""
    return lambda: execute("""
        update assignments set
          scheduled_start = (date_trunc('day', now() at time zone 'Asia/Jakarta')
                             + interval '12 hours') at time zone 'Asia/Jakarta',
          scheduled_end = (date_trunc('day', now() at time zone 'Asia/Jakarta')
                           + interval '14 hours') at time zone 'Asia/Jakarta'
    """)


def test_dashboard_awal(get):
    assert get("/supervisor/dashboard") == {
        "area": seed.AREA,
        "pending_proposals": 0,
        "pending_reports": 0,
        "total_units": WAREHOUSE_UNITS + STORE_UNITS + CARRIED_UNITS,
        "open_requests": 0,
        "tasks_today": {"done": 0, "total": 0},
        "scheduled_return_units": 0,
        "low_stock_items": LOW,
        "unreviewed_discrepancies": 0,
    }


def test_dashboard_mengikuti_kejadian(get, post, make_task, make_assignment, today_noon):
    items = [{"product_id": KRP1, "qty": 5}]
    post("/requests", items=items)
    served = post("/requests", items=items)
    post("/stock-reports", items=[{"product_id": KRP1, "actual_qty": 3}])
    returned = post("/returns", product_id=KRP1, qty=2, reason="unsold")
    make_task()
    make_assignment("assigned", qty=5, request_id=served["id"])
    make_assignment("assigned", qty=2, return_id=returned["id"])
    make_assignment("received_with_discrepancy")
    make_assignment("failed")
    today_noon()
    body = get("/supervisor/dashboard")
    picked = ("pending_proposals", "pending_reports", "open_requests", "scheduled_return_units")
    assert [body[name] for name in picked] == [1, 1, 1, 2]
    assert body["unreviewed_discrepancies"] == 1
    assert body["tasks_today"] == {"done": 1, "total": 4}


def test_monitoring_stok(get, make_task):
    make_task()
    body = get("/supervisor/stock")
    assert body["total_units"] == WAREHOUSE_UNITS + STORE_UNITS + CARRIED_UNITS
    assert body["warehouse"]["name"] == seed.WAREHOUSE
    [item] = [i for i in body["warehouse"]["items"] if i["product"]["id"] == KRP1]
    assert [item[k] for k in ("on_hand", "reserved", "available", "returned")] == [50, 0, 50, 0]
    assert [s["total_units"] for s in body["sales"]] == [sum(row) for row in seed.CARRIED]
    assert len(body["stores"]) == len(seed.STORES)
    assert sum(s["low_stock_count"] for s in body["stores"]) == LOW

    attention = body["needs_attention"]
    assert len(attention) == LOW
    statuses = [row["stock_status"] for row in attention]
    assert statuses == sorted(statuses)  # empty sebelum low
    planned = [row for row in attention if row["proposal_id"]]
    assert [(r["store"]["id"], r["product"]["id"]) for r in planned] == [(MELATI, KRP1)]


def test_monitoring_sales(get, post, make_assignment, today_noon):
    done, waiting = make_assignment("received"), make_assignment("shipped")
    today_noon()
    post(
        "/visits",
        email=SALES,
        store_id=MELATI,
        visited_at="2026-12-22T10:00:00+07:00",
        result="Stok dicek",
    )
    body = get("/supervisor/sales")
    assert body["tasks_today"] == {"done": 1, "total": 2}
    *assignments, visit = body["recent"]  # terbaru lebih dulu
    assert (visit["type"], visit["status"], visit["assignment_id"]) == ("visit", None, None)
    assert {a["assignment_id"]: a["status"] for a in assignments} == {
        str(done): "received",
        str(waiting): "shipped",
    }
    assert {a["store"]["name"] for a in body["recent"]} == {"Toko Melati"}


def test_dashboard_sales(get, make_assignment, today_noon):
    empty = get("/sales/me/dashboard", SALES)
    assert empty == {
        "route": empty["route"],
        "tasks_today": {"done": 0, "total": 0},
        "next_assignment": None,
        "carried_units": sum(seed.CARRIED[0]),
    }
    assert empty["route"]["name"] == seed.ROUTES[0]

    make_assignment("arrived")
    following = make_assignment("assigned")
    make_assignment("assigned", sales="sales2@stoq.example")
    today_noon()
    body = get("/sales/me/dashboard", SALES)
    assert body["tasks_today"] == {"done": 1, "total": 2}
    assert body["next_assignment"]["id"] == str(following)


def test_tugas_dihitung_pada_hari_dituntaskan(get, make_assignment, today_noon, execute):
    early = make_assignment("arrived")  # jadwal besok, diserahkan hari ini
    old = make_assignment("received")  # jadwal hari ini, diserahkan kemarin
    make_assignment("assigned")
    today_noon()
    shift = "update assignments set {} where id = :id"
    execute(
        shift.format(
            "arrived_at = now(), scheduled_start = scheduled_start + interval '1 day', "
            "scheduled_end = scheduled_end + interval '1 day'"
        ),
        id=early,
    )
    execute(
        shift.format("arrived_at = now() - interval '1 day', completed_at = now()"),
        id=old,
    )
    expected = {"done": 1, "total": 2}
    assert get("/sales/me/dashboard", SALES)["tasks_today"] == expected
    assert get("/supervisor/sales")["tasks_today"] == expected
    assert get("/supervisor/dashboard")["tasks_today"] == expected
