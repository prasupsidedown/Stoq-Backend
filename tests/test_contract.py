import uuid

import pytest

from app.main import app
from scripts.export_openapi import TARGET, render

ID = str(uuid.uuid4())
S, L, V = "store", "sales", "supervisor"
ITEMS = [{"product_id": ID, "qty": 1}]
EMAIL = {S: "toko@stoq.example", L: "sales@stoq.example", V: "spv@stoq.example"}

# (method, path, body, role yang diizinkan)
ENDPOINTS = [
    ("GET", "/stores", None, {S, L, V}),
    ("GET", f"/stores/{ID}/inventory", None, {S, L, V}),
    ("GET", f"/stores/{ID}/sales", None, {V}),
    ("GET", "/requests", None, {S, V}),
    ("POST", "/requests", {"items": ITEMS}, {S}),
    ("POST", f"/requests/{ID}/reject", {"reason": "x"}, {V}),
    ("GET", "/stock-reports", None, {S, L, V}),
    (
        "POST",
        "/stock-reports",
        {"store_id": ID, "items": [{"product_id": ID, "actual_qty": 0}]},
        {S, L},
    ),
    ("PUT", f"/stock-reports/{ID}/photos/1", {}, {S, L}),
    ("GET", f"/stock-reports/{ID}/photos/1", None, {S, L, V}),
    ("POST", f"/stock-reports/{ID}/review", {"decision": "validate"}, {V}),
    ("GET", "/returns", None, {S, V}),
    ("POST", "/returns", {"product_id": ID, "qty": 1, "reason": "unsold"}, {S}),
    ("GET", "/visits", None, {L, V}),
    (
        "POST",
        "/visits",
        {"store_id": ID, "visited_at": "2026-12-22T10:30:00+07:00", "result": "x"},
        {L},
    ),
    ("GET", "/activities", None, {L, V}),
    ("GET", "/sales/me/dashboard", None, {L}),
    ("GET", "/sales/me/inventory", None, {L}),
    ("GET", "/assignments", None, {S, L, V}),
    ("GET", f"/assignments/{ID}", None, {S, L, V}),
    ("POST", f"/assignments/{ID}/ship", None, {L}),
    ("POST", f"/assignments/{ID}/fail", {"reason": "x"}, {L}),
    ("POST", f"/assignments/{ID}/deliver", {"items": ITEMS}, {L}),
    ("POST", f"/assignments/{ID}/pickup", {"items": ITEMS}, {L}),
    ("POST", f"/assignments/{ID}/receive", {"items": ITEMS}, {S}),
    ("POST", f"/assignments/{ID}/review-discrepancy", {"note": "x"}, {V}),
    ("GET", "/supervisor/dashboard", None, {V}),
    ("GET", "/supervisor/stock", None, {V}),
    ("GET", "/supervisor/sales", None, {V}),
    ("GET", "/agent/runs", None, {V}),
    ("POST", "/agent/runs", {}, {V}),
    ("GET", "/proposals", None, {V}),
    ("GET", f"/proposals/{ID}", None, {V}),
    ("PATCH", f"/proposals/{ID}", {"revision": 1, "tasks": [{"task_id": ID, "items": ITEMS}]}, {V}),
    ("POST", f"/proposals/{ID}/approve", {"revision": 1}, {V}),
    ("POST", f"/proposals/{ID}/reject", {"revision": 1, "note": "x"}, {V}),
    ("POST", f"/proposals/{ID}/request-revision", {"revision": 1, "note": "x"}, {V}),
]


@pytest.mark.parametrize(("method", "path", "body", "allowed"), ENDPOINTS)
def test_rbac_setiap_endpoint(client, auth, method, path, body, allowed):
    key = {"Idempotency-Key": str(uuid.uuid4())}
    assert client.request(method, path, json=body, headers=key).status_code == 401
    for role, email in EMAIL.items():
        response = client.request(method, path, json=body, headers=key | auth(email))
        status = response.status_code
        assert (status != 403) == (role in allowed), f"{role}: {status}"
        assert status not in {401, 500}
        assert "VALIDATION_ERROR" not in response.text


def test_semua_endpoint_tercakup_uji_rbac():
    public = {"/auth/login", "/auth/refresh", "/auth/logout", "/me", "/health"}
    documented = {
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items()
        for method in methods
        if path not in public
    }
    tested = set()
    for method, path, *_ in ENDPOINTS:
        path = path.replace("/photos/1", "/photos/{}")
        parts = path.split("/")
        tested.add((method, "/".join("{}" if part == ID else part for part in parts)))
    normalized = {
        (method, "/".join("{}" if part.startswith("{") else part for part in path.split("/")))
        for method, path in documented
    }
    assert tested == normalized


@pytest.mark.parametrize("qty", [0, -1, 1.5, "5", True, None])
def test_jumlah_request_tidak_valid_ditolak(client, auth, qty):
    response = client.post(
        "/requests",
        json={"items": [{"product_id": ID, "qty": qty}]},
        headers=auth(EMAIL[S]) | {"Idempotency-Key": ID},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_field_tambahan_dan_produk_ganda_ditolak(client, auth):
    headers = auth(EMAIL[S]) | {"Idempotency-Key": ID}
    for body in ({"items": ITEMS, "status": "approved"}, {"items": ITEMS * 2}):
        assert client.post("/requests", json=body, headers=headers).status_code == 422


@pytest.mark.parametrize(
    ("path", "body"),
    [
        (f"/stock-reports/{ID}/review", {"decision": "request_revision"}),
        (f"/stock-reports/{ID}/review", {"decision": "reject", "note": "x"}),
        (f"/proposals/{ID}/reject", {"revision": 1}),
    ],
)
def test_keputusan_supervisor_wajib_beralasan(client, auth, path, body):
    assert client.post(path, json=body, headers=auth(EMAIL[V])).status_code == 422


@pytest.mark.parametrize("tasks", [[], [{"task_id": ID}], [{"task_id": ID, "sales_id": ID}] * 2])
def test_edit_rencana_kosong_atau_ganda_ditolak(client, auth, tasks):
    body = {"revision": 1, "tasks": tasks}
    response = client.patch(f"/proposals/{ID}", json=body, headers=auth(EMAIL[V]))
    assert response.status_code == 422


def test_openapi_json_mutakhir():
    assert TARGET.read_text(encoding="utf-8") == render(), (
        "Jalankan: python -m scripts.export_openapi"
    )
