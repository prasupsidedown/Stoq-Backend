import re

import pytest

from app.main import SITE


def test_landing_page_tampil_di_alamat_utama(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<h1>" in response.text
    assert client.head("/").status_code == 200


def test_semua_berkas_landing_page_tersedia(client):
    sources = [(SITE / "index.html"), *(SITE / "assets").glob("site.*")]
    text = "\n".join(path.read_text(encoding="utf-8") for path in sources)
    paths = set(re.findall(r'"(?:https://stoq-api-rkdd\.onrender\.com)?(/assets/[^"$]+)"', text))
    paths |= {f"/assets/{path}" for path in re.findall(r"url\((fonts/[^)]+)\)", text)}
    paths |= {f"/assets/img/{name}.webp" for name in re.findall(r"img: '([^']+)'", text)}
    assert len(paths) > 15
    missing = [path for path in sorted(paths) if client.get(path).status_code != 200]
    assert missing == []


@pytest.mark.parametrize("path", ["/assets/tidak-ada.css", "/assets/../main.py", "/tidak-ada"])
def test_berkas_lain_tidak_terbuka(client, path):
    assert client.get(path).status_code == 404
