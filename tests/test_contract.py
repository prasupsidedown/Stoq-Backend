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
    ("POST", f"/stock-reports/{ID}/review", {"decision": "approve"}, {V}),
    ("GET", "/assignments", None, {S, L, V}),
    ("GET", f"/assignments/{ID}", None, {S, L, V}),
    ("POST", f"/assignments/{ID}/ship", None, {L}),
    ("POST", f"/assignments/{ID}/fail", {"reason": "x"}, {L}),
    (
        "POST",
        f"/assignments/{ID}/receive",
        {"items": [{"product_id": ID, "received_qty": 1}]},
        {S},
    ),
    ("POST", f"/assignments/{ID}/review-discrepancy", {"note": "x"}, {V}),
    ("GET", "/supervisor/dashboard", None, {V}),
    ("GET", "/agent/runs", None, {V}),
    ("POST", "/agent/runs", {}, {V}),
    ("GET", "/proposals", None, {V}),
    ("GET", f"/proposals/{ID}", None, {V}),
    ("PATCH", f"/proposals/{ID}", {"revision": 1, "items": ITEMS}, {V}),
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


def test_openapi_json_mutakhir():
    assert TARGET.read_text(encoding="utf-8") == render(), (
        "Jalankan: python -m scripts.export_openapi"
    )
