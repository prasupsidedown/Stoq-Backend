import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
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

DESCRIPTION = """
Backend STOQ, aplikasi manajemen konsinyasi.

- Kirim `Authorization: Bearer <access_token>` di semua endpoint selain login, refresh, dan health.
- Semua error berbentuk `{"error": {"code", "message", "details"}}`. Logika aplikasi memakai `code`.
- Waktu memakai ISO 8601 UTC. Jumlah barang selalu bilangan bulat.
"""

# Uvicorn hanya mengatur log miliknya; tanpa ini log INFO aplikasi tidak pernah muncul.
stoq_logger = logging.getLogger("stoq")
stoq_logger.setLevel(logging.INFO)
if not stoq_logger.handlers:
    stoq_logger.addHandler(logging.StreamHandler())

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
