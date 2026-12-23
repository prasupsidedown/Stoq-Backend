"""Buat .env lokal dengan secret acak. Tidak menimpa .env yang sudah ada."""

import json
import secrets
import sys
import time
import uuid
from pathlib import Path

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

ENV = Path(__file__).resolve().parent.parent / ".env"
ISSUER = "stoq-local"


def main() -> None:
    if ENV.exists():
        sys.exit(".env sudah ada; hapus dulu jika memang ingin membuat ulang.")

    kid = str(uuid.uuid4())
    private_key = ec.generate_private_key(ec.SECP256R1())
    jwk = jwt.algorithms.ECAlgorithm.to_jwk(private_key, as_dict=True)
    jwk |= {"kid": kid, "alg": "ES256", "use": "sig", "key_ops": ["sign", "verify"]}

    now = int(time.time())
    service_token = jwt.encode(
        {
            "role": "service_role",
            "iss": ISSUER,
            "aud": "authenticated",
            "sub": str(uuid.uuid4()),
            "iat": now,
            "exp": now + 365 * 24 * 3600,
        },
        private_key,
        algorithm="ES256",
        headers={"kid": kid},
    )
    db_password = secrets.token_hex(16)
    values = {
        "POSTGRES_PASSWORD": db_password,
        "LOCAL_JWT_SECRET": secrets.token_hex(32),
        "LOCAL_JWT_KEYS": f"'{json.dumps([jwk], separators=(',', ':'))}'",
        "DATABASE_URL": f"postgresql://postgres:{db_password}@127.0.0.1:54322/postgres",
        "SUPABASE_AUTH_URL": "http://127.0.0.1:9999",
        "SUPABASE_PUBLISHABLE_KEY": "",
        "AUTH_JWT_ISSUER": ISSUER,
        "CORS_ORIGINS": "[]",
        "SUPABASE_SECRET_KEY": service_token,
        "SEED_PASSWORD": secrets.token_urlsafe(9),
        "ALLOW_DEMO_RESET": "true",
    }
    body = "\n".join(f"{key}={value}" for key, value in values.items())
    ENV.write_text(
        f"# Dibuat scripts/init_env.py untuk lokal. Jangan di-commit.\n{body}\n", encoding="utf-8"
    )
    print("OK: .env dibuat. Password akun demo ada di SEED_PASSWORD.")


if __name__ == "__main__":
    main()
