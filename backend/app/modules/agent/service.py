"""Antrean dan eksekusi analisis agent. Transaksi database tidak pernah menunggu LLM."""

import json
import logging
import uuid
from collections.abc import Sequence
from datetime import datetime

from fastapi import BackgroundTasks
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import get_settings
from app.core.db import get_engine
from app.core.errors import AppError, not_found
from app.models import AgentRun, Route, Store, User
from app.modules.agent.llm import get_llm
from app.modules.agent.planner import WIB, build_findings, build_plan, load_state
from app.modules.agent.schemas import AgentRunOut
from app.modules.agent.tools import TIME_FORMAT, Context, describe_plan, find_active_proposal

logger = logging.getLogger("stoq.agent")

# Run yang lebih lama dari ini dianggap terputus, misalnya karena server restart.
STALE_RUNS = text("""
    update agent_runs set status = 'failed', error_code = 'INTERRUPTED',
      error_message = 'Analisis terputus. Silakan ulangi.', finished_at = now()
    where status in ('queued', 'running') and created_at < now() - interval '10 minutes'
""")


def _out(run: AgentRun) -> AgentRunOut:
    ids = [t.result_summary.get("proposal_id") for t in run.tools if t.status == "succeeded"]
    fields = set(AgentRunOut.model_fields) - {"proposal_ids"}
    return AgentRunOut.model_validate(
        {name: getattr(run, name) for name in fields}
        | {"proposal_ids": list(dict.fromkeys(id_ for id_ in ids if id_))},
        from_attributes=True,
    )


def list_runs(db: Session, user: User) -> list[AgentRunOut]:
    runs: Sequence[AgentRun] = db.scalars(
        select(AgentRun)
        .where(AgentRun.organization_id == user.organization_id)
        .options(joinedload(AgentRun.route), selectinload(AgentRun.tools))
        .order_by(AgentRun.created_at.desc(), AgentRun.id)
        .limit(50)
    ).all()
    return [_out(run) for run in runs]


def enqueue(
    db: Session,
    background: BackgroundTasks,
    user: User,
    route_id: uuid.UUID | None,
    trigger: str,
) -> AgentRunOut:
    """Jadwalkan analisis. Bila analisis yang sama masih berjalan, kembalikan yang itu."""
    if route_id:
        route = db.get(Route, route_id)
        if route is None or route.organization_id != user.organization_id:
            raise not_found("Rute tidak ditemukan.")
    # Klik ganda menunggu di sini, jadi tidak membuat dua analisis.
    db.execute(text("select pg_advisory_xact_lock(hashtext('agent_runs'))"))
    db.execute(STALE_RUNS)
    same_kind = (
        AgentRun.trigger == "revision"
        if trigger == "revision"
        else (AgentRun.trigger != "revision")
    )
    run = db.scalar(
        select(AgentRun).where(
            AgentRun.organization_id == user.organization_id,
            AgentRun.route_id.is_not_distinct_from(route_id),
            AgentRun.status == "queued"
            if trigger == "revision"
            else AgentRun.status.in_(("queued", "running")),
            same_kind,
        )
    )
    if run is None:
        run = AgentRun(
            id=uuid.uuid4(),
            organization_id=user.organization_id,
            route_id=route_id,
            trigger=trigger,
            triggered_by=user.id,
            status="queued",
        )
        db.add(run)
        db.flush()
        db.refresh(run)
        # Dijalankan setelah transaksi ini di-commit dan respons terkirim.
        background.add_task(execute_run, run.id)
    return _out(run)


def auto_run(
    db: Session,
    background: BackgroundTasks,
    user: User,
    store_id: uuid.UUID | None,
    trigger: str,
) -> None:
    """Analisis otomatis setelah toko mengirim data; aktif bila AGENT_AUTO_RUN=true."""
    if not get_settings().agent_auto_run or store_id is None:
        return
    if route_id := db.scalar(select(Store.route_id).where(Store.id == store_id)):
        enqueue(db, background, user, route_id, trigger)


def execute_run(run_id: uuid.UUID) -> None:
    with Session(get_engine(), expire_on_commit=False) as db, db.begin():
        run = db.scalar(
            update(AgentRun)
            .where(AgentRun.id == run_id, AgentRun.status == "queued")
            .values(status="running", started_at=func.now(), attempts=AgentRun.attempts + 1)
            .returning(AgentRun)
        )
        if run is None:
            return
        routes = select(Route).where(Route.organization_id == run.organization_id)
        if run.route_id:
            routes = routes.where(Route.id == run.route_id)
        routes = db.scalars(routes.order_by(Route.name)).all()

    summaries, findings, failure = [], [], None
    for route in routes:
        try:
            summary, found = _analyze(run, route)
            findings += found
        except Exception as exc:
            code, summary = _explain(exc)
            failure = failure or (code, f"{route.name}: {summary}")
        summaries.append(f"{route.name}: {summary.removeprefix(f'{route.name}: ')}")

    with Session(get_engine()) as db, db.begin():
        db.execute(
            update(AgentRun)
            .where(AgentRun.id == run_id)
            .values(
                status="failed" if failure else "succeeded",
                error_code=failure[0] if failure else None,
                error_message=failure[1] if failure else None,
                summary="\n".join(summaries),
                findings=findings,
                finished_at=func.now(),
            )
        )


def _explain(exc: Exception) -> tuple[str, str]:
    """Pesan aman untuk pengguna; rincian teknis hanya masuk log server."""
    if isinstance(exc, AppError):
        return exc.code, exc.message
    logger.error("Analisis agent gagal", exc_info=exc)
    name = type(exc).__name__
    if name == "GraphRecursionError":
        return "MAX_STEPS_REACHED", "Agent tidak selesai dalam batas langkah."
    if "RateLimit" in name:
        return "LLM_RATE_LIMITED", "Kuota LLM sedang habis. Coba lagi nanti."
    if "Timeout" in name:
        return "LLM_TIMEOUT", "LLM terlalu lama menjawab. Silakan ulangi."
    return "AGENT_FAILED", "Analisis gagal. Silakan ulangi."


def _analyze(run: AgentRun, route: Route) -> tuple[str, list[dict]]:
    # LangGraph berat dimuat, jadi ditunda supaya server cepat bangun dari tidur.
    from app.modules.agent.graph import run_agent

    ctx = Context(run.id, run.organization_id, route.id)
    revising = run.trigger == "revision"
    with Session(get_engine(), expire_on_commit=False) as db, db.begin():
        active = find_active_proposal(db, route.id)
        if revising:
            if active is None or active.status != "needs_revision":
                raise AppError(409, "INVALID_STATUS", "Tidak ada rencana yang menunggu revisi.")
            ctx.proposal_id, ctx.revision = active.id, active.revision
            findings, planned = [], True
            now = datetime.now(WIB).strftime(TIME_FORMAT)
            message = f"Waktu sekarang {now} WIB. Catatan supervisor: {active.decision_note}"
        else:
            if active:
                return f"Rencana {active.code} masih aktif, tidak dibuat rencana baru.", []
            state = load_state(db, run.organization_id)
            tasks = build_plan(db, state, run.organization_id, route.id)
            findings, planned = build_findings(state, route.id, tasks), bool(tasks)
            # Rencana ikut di pesan supaya LLM tidak perlu beberapa panggilan untuk membacanya.
            plan = json.dumps(
                describe_plan(state, tasks), ensure_ascii=False, separators=(",", ":")
            )
            message = f"Susun rencana distribusi untuk {route.name}. Rencana resmi: {plan}"
    if not planned:
        # Tidak ada yang bisa direncanakan, jadi kuota LLM tidak dipakai.
        note = (
            "Ada kebutuhan yang belum bisa dipenuhi." if findings else "Tidak ada kebutuhan baru."
        )
        return note, findings
    summary = run_agent(get_llm(), ctx, message)
    if not ctx.done:
        # Klaim LLM tidak dianggap berhasil tanpa rencana yang benar-benar tersimpan.
        code = "REVISION_NOT_CREATED" if revising else "PROPOSAL_NOT_CREATED"
        raise AppError(409, code, summary[:500] or "Agent tidak menyimpan rencana.")
    return summary, findings
