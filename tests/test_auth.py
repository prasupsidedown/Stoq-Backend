import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import text

DEMO = {
    "toko@stoq.example": "store",
    "sales@stoq.example": "sales",
    "spv@stoq.example": "supervisor",
}


@pytest.mark.parametrize(("email", "role"), DEMO.items())
def test_login_mengembalikan_role(client, fake_gotrue, email, role):
    response = client.post("/auth/login", json={"email": email, "password": "benar"})
    assert response.status_code == 200
    user = response.json()["user"]
    assert user["role"] == role
    assert (user["store"] is not None) == (role == "store")
    assert (user["route"] is not None) == (role == "sales")
    assert user["organization"]["area"] == "Sidoarjo"

    token = response.json()["access_token"]
    me = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json() == user


def test_login_gagal_tidak_membocorkan_email(client, fake_gotrue):
    wrong_password = client.post(
        "/auth/login", json={"email": "toko@stoq.example", "password": "salah"}
    )
    unknown_email = client.post(
        "/auth/login", json={"email": "asing@stoq.example", "password": "salah"}
    )
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_login_menolak_role_dari_klien(client, fake_gotrue):
    response = client.post(
        "/auth/login",
        json={"email": "toko@stoq.example", "password": "benar", "role": "supervisor"},
    )
    assert response.status_code == 422
    assert "benar" not in response.text


def test_tanpa_token_ditolak(client):
    response = client.get("/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_token_tidak_sah_ditolak(client, user_ids, make_token):
    spv = user_ids["spv@stoq.example"]
    tokens = {
        "acak": "bukan.jwt.valid",
        "kedaluwarsa": make_token(spv, exp=int(time.time()) - 60),
        "kunci lain": make_token(spv, key=ec.generate_private_key(ec.SECP256R1())),
        "alg none": jwt.encode({"sub": str(spv)}, None, algorithm="none"),
        "hs256": make_token(spv, key="x" * 32, algorithm="HS256"),
        "audience": make_token(spv, aud="anon"),
        "issuer": make_token(spv, iss="lain"),
        "sub bukan uuid": make_token("admin"),
    }
    for name, token in tokens.items():
        response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401, name


def test_selisih_jam_kecil_dengan_supabase_ditoleransi(client, user_ids, make_token):
    def status(detik):
        token = make_token(user_ids["spv@stoq.example"], iat=int(time.time()) + detik)
        return client.get("/me", headers={"Authorization": f"Bearer {token}"}).status_code

    assert status(5) == 200
    assert status(120) == 401


def test_klaim_role_di_token_diabaikan(client, user_ids, make_token):
    token = make_token(user_ids["toko@stoq.example"], role="supervisor")
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/me", headers=headers).json()["role"] == "store"
    assert client.get("/supervisor/dashboard", headers=headers).status_code == 403


def test_akun_tidak_terdaftar_atau_nonaktif_ditolak(client, engine, user_ids, auth, make_token):
    stranger = {"Authorization": f"Bearer {make_token(uuid.uuid4())}"}
    assert client.get("/me", headers=stranger).status_code == 403

    params = {"id": user_ids["toko10@stoq.example"]}
    with engine.begin() as db:
        db.execute(text("update users set active = false where id = :id"), params)
    try:
        response = client.get("/me", headers=auth("toko10@stoq.example"))
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "ACCOUNT_INACTIVE"
    finally:
        with engine.begin() as db:
            db.execute(text("update users set active = true where id = :id"), params)
