from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import Db
from app.core.errors import register_error_handlers
from app.modules.activities.router import router as activities_router
from app.modules.agent.router import router as agent_router
from app.modules.assignments.router import router as assignments_router
from app.modules.auth.router import router as auth_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.proposals.router import router as proposals_router
from app.modules.requests.router import router as requests_router
from app.modules.returns.router import router as returns_router
from app.modules.sales.router import router as sales_router
from app.modules.stock_reports.router import router as stock_reports_router
from app.modules.stores.router import router as stores_router
from app.modules.visits.router import router as visits_router

SITE = Path(__file__).parent / "site"
DESCRIPTION = """
Backend STOQ, aplikasi manajemen konsinyasi.

- Kirim `Authorization: Bearer <access_token>` di semua endpoint selain login, refresh, dan health.
- Semua error berbentuk `{"error": {"code", "message", "details"}}`. Logika aplikasi memakai `code`.
- Waktu memakai ISO 8601 UTC. Jumlah barang selalu bilangan bulat.
"""

app = FastAPI(title="STOQ API", version="0.1.0", description=DESCRIPTION)
register_error_handlers(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["GET", "POST", "PUT", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)

for router in (
    auth_router,
    stores_router,
    requests_router,
    returns_router,
    stock_reports_router,
    sales_router,
    visits_router,
    assignments_router,
    activities_router,
    dashboard_router,
    agent_router,
    proposals_router,
):
    app.include_router(router)


@app.get("/health", tags=["Sistem"], summary="Cek API dan database")
def health(db: Db) -> dict[str, str]:
    db.execute(text("select 1"))
    return {"status": "ok"}


@app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
def landing() -> FileResponse:
    return FileResponse(SITE / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/assets", StaticFiles(directory=SITE / "assets"), name="assets")
