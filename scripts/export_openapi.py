"""Tulis kontrak API ke docs/openapi.json untuk tim mobile: python -m scripts.export_openapi"""

import json
from pathlib import Path

from app.main import app

TARGET = Path(__file__).resolve().parent.parent / "docs" / "openapi.json"


def render() -> str:
    return json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    TARGET.write_text(render(), encoding="utf-8", newline="\n")
    print(f"OK: {TARGET}")
