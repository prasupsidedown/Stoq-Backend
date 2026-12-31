"""Tool yang boleh dipanggil LLM.

LLM memakai nama toko, SKU, dan nomor tugas (T1, T2), bukan id database. Tidak ada tool untuk
menyetujui atau mengeksekusi rencana.
"""

import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_engine
from app.core.errors import AppError
from app.models import Proposal, ToolLog
from app.modules.agent.planner import WIB, State, TaskDraft, build_plan, load_state
from app.modules.agent.rules import explain
from app.modules.proposals import service as proposals

if TYPE_CHECKING:
    from langchain_core.tools import BaseTool

# Skema tool sengaja longgar: provider menolak seluruh jawaban LLM bila satu argumen tidak cocok.
# Isinya divalidasi di sini supaya LLM menerima pesan error dan bisa memperbaikinya.
MAX_TEXT = 500
MAX_REASON = 1000  # satu tugas bisa berisi beberapa barang
TIME_FORMAT = "%Y-%m-%d %H:%M"
When = Annotated[str | None, Field(description="Format YYYY-MM-DD HH:MM, waktu WIB.")]


class TaskReason(BaseModel):
    task: str = Field(description="Nomor tugas, misalnya T1.")
    reason: str


class ItemChange(BaseModel):
    sku: str
    qty: int = Field(description="0 menghapus barang ini dari tugas.")


class TaskChange(BaseModel):
    task: str = Field(description="Nomor tugas, misalnya T1.")
    remove: bool = Field(default=False, description="true membatalkan tugas ini.")
    items: list[ItemChange] = Field(default=[], description="Hanya barang yang jumlahnya berubah.")
    sales: str | None = Field(default=None, description="Nama sales pengganti.")
    start: When = None
    end: When = None
    reason: str


@dataclass
class Context:
    """Satu percakapan agent terikat ke satu run dan satu rute."""

    run_id: uuid.UUID
    organization_id: uuid.UUID
    route_id: uuid.UUID
    # Terisi saat agent merevisi rencana yang sudah ada.
    proposal_id: uuid.UUID | None = None
    revision: int | None = None
    done: bool = field(default=False)
    summary: str | None = None


def describe_plan(state: State, tasks: list[TaskDraft]) -> list[dict]:
    names = {s.id: s.name for rows in state.sales.values() for s in rows}
    remaining = {key: need.desired_qty for key, need in state.needs.items()}
    result = []
    for number, task in enumerate(tasks, start=1):
        items, why = [], []
        for product_id, qty in task.items.items():
            product = state.products[product_id]
            item = {"sku": product.sku, "name": product.name, "qty": qty}
            if task.destination_store_id:
                key = task.destination_store_id, product_id
                need = state.needs[key]
                remaining[key] -= qty
                item |= {
                    "need": need.desired_qty,
                    "still_missing": max(0, remaining[key]),
                    "provisional": need.observed_qty is not None,
                }
                text = explain(need)
                if item["still_missing"]:
                    text += f" Masih kurang {item['still_missing']}."
            else:
                text = f"Retur {qty} siap dijemput."
            why.append(f"{product.name}: {text}" if len(task.items) > 1 else text)
            items.append(item)
        stores = {id_: state.stores[id_].name for id_ in task.store_ids}
        result.append(
            {
                "task": f"T{number}",
                "type": task.type,
                "from": stores.get(task.source_store_id, "gudang"),
                "to": stores.get(task.destination_store_id, "gudang"),
                "sales": names.get(task.sales_id, "tidak aktif"),
                "start": task.scheduled_start.astimezone(WIB).strftime(TIME_FORMAT),
                "end": task.scheduled_end.astimezone(WIB).strftime(TIME_FORMAT),
                "items": items,
                "why": " ".join(why),
            }
        )
    return result


def _find(tasks: list[TaskDraft], label: str) -> TaskDraft:
    number = label.strip().upper().removeprefix("T")
    if not number.isdigit() or not 1 <= int(number) <= len(tasks):
        raise AppError(422, "INVALID_TASK", f"Tugas {label} tidak ada.")
    return tasks[int(number) - 1]


def _parse_time(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError as exc:
        message = f"Waktu {value} tidak valid. Pakai format YYYY-MM-DD HH:MM."
        raise AppError(422, "INVALID_SCHEDULE", message) from exc
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=WIB)


def _apply(state: State, tasks: list[TaskDraft], changes: list[TaskChange]) -> list[TaskDraft]:
    skus = {product.sku: product.id for product in state.products.values()}
    sales = {s.name: s.id for rows in state.sales.values() for s in rows}
    removed = set()
    for change in changes:
        task = _find(tasks, change.task)
        task.reason = change.reason[:MAX_REASON]
        if change.remove:
            removed.add(id(task))
        if change.items and task.type == "return_pickup":
            raise AppError(422, "INVALID_TASK", "Jumlah penjemputan retur tidak bisa diubah.")
        for item in change.items:
            if item.sku not in skus:
                raise AppError(422, "INVALID_PRODUCT", f"SKU {item.sku} tidak ada.")
            if not 0 <= item.qty <= 1_000_000:
                raise AppError(422, "INVALID_QUANTITY", f"Jumlah {item.qty} tidak valid.")
            task.items[skus[item.sku]] = item.qty
        task.items = {product: qty for product, qty in task.items.items() if qty}
        if change.sales:
            if change.sales not in sales:
                raise AppError(422, "INVALID_SALES", f"Sales {change.sales} tidak ada.")
            task.sales_id = sales[change.sales]
        for name, value in (("scheduled_start", change.start), ("scheduled_end", change.end)):
            if value:
                setattr(task, name, _parse_time(value))
    return [task for task in tasks if task.items and id(task) not in removed]


def make_tools(ctx: Context) -> "list[BaseTool]":
    from langchain_core.tools import tool

    def call(name: str, fn: Callable[[Session, State], dict | list]) -> str:
        """Satu pemanggilan tool = satu transaksi, dicatat ke tool_logs walau gagal."""
        started, error = datetime.now(UTC), None
        try:
            with Session(get_engine(), expire_on_commit=False) as db, db.begin():
                data = fn(db, load_state(db, ctx.organization_id))
        except AppError as exc:
            error, data = exc.code, {"message": exc.message}
            if exc.details:
                data["details"] = exc.details
        except Exception:
            error, data = "INTERNAL_ERROR", {"message": "Tool gagal dijalankan."}
        summary = data if isinstance(data, dict) else {"count": len(data), "items": data[:20]}
        with Session(get_engine()) as db, db.begin():
            db.add(
                ToolLog(
                    run_id=ctx.run_id,
                    tool_name=name,
                    status="failed" if error else "succeeded",
                    result_summary=summary,
                    error_code=error,
                    started_at=started,
                    finished_at=datetime.now(UTC),
                )
            )
        body = {"ok": False, "error": error} | data if error else {"ok": True, "data": data}
        return json.dumps(body, ensure_ascii=False, separators=(",", ":"))

    def here(state: State, store_id: uuid.UUID) -> bool:
        store = state.stores.get(store_id)
        return store is not None and store.route_id == ctx.route_id

    def fresh_plan(db: Session, state: State) -> list[TaskDraft]:
        return build_plan(db, state, ctx.organization_id, ctx.route_id)

    def current_plan(db: Session) -> tuple[Proposal, list[TaskDraft]]:
        proposal = proposals.lock_proposal(db, ctx.organization_id, ctx.proposal_id, ctx.revision)
        return proposal, [draft for _, draft in proposals.to_drafts(db, proposal)]

    @tool
    def get_store_inventory() -> str:
        """Stok toko di rute ini yang menipis, habis, atau sedang diminta tokonya."""

        def read(db, state):
            return [
                {
                    "store": state.stores[n.store_id].name,
                    "sku": state.products[n.product_id].sku,
                    "recorded": n.recorded_qty,
                    "unvalidated_observation": n.observed_qty,
                    "incoming": n.incoming_qty,
                    "reorder_point": n.reorder_point,
                    "target": n.target_stock,
                }
                for n in sorted(state.needs.values(), key=lambda n: n.priority)
                if here(state, n.store_id) and n.desired_qty
            ]

        return call("get_store_inventory", read)

    @tool
    def get_pending_requests() -> str:
        """Permintaan barang dan retur dari toko di rute ini yang belum ditangani."""

        def read(db, state):
            rows = [("request", r) for r in state.requests]
            rows += [("return", r) for r in state.returns.values() if not r.scheduled]
            return [
                {
                    "kind": kind,
                    "store": state.stores[r.store_id].name,
                    "sku": state.products[r.product_id].sku,
                    "qty": int(r.qty),
                }
                for kind, r in rows
                if here(state, r.store_id)
            ]

        return call("get_pending_requests", read)

    @tool
    def get_warehouse_inventory(skus: list[str]) -> str:
        """Stok gudang yang tersedia untuk daftar SKU."""

        def read(db, state):
            available = {p.sku: state.warehouse.get(p.id, 0) for p in state.products.values()}
            if unknown := [sku for sku in skus if sku not in available]:
                raise AppError(422, "INVALID_PRODUCT", f"SKU tidak ada: {', '.join(unknown)}")
            return {sku: available[sku] for sku in skus}

        return call("get_warehouse_inventory", read)

    @tool
    def get_available_sales() -> str:
        """Sales yang menangani tiap toko di rute ini beserta jumlah tugas aktifnya."""

        def read(db, state):
            return {
                state.stores[id_].name: [
                    {"name": s.name, "active_tasks": s.active_tasks} for s in rows
                ]
                for id_, rows in state.sales.items()
                if here(state, id_)
            }

        return call("get_available_sales", read)

    @tool
    def calculate_restock() -> str:
        """Hitung rencana resmi terbaru: tugas, jumlah, sales, dan jadwal."""
        return call(
            "calculate_restock", lambda db, state: describe_plan(state, fresh_plan(db, state))
        )

    @tool
    def create_restock_proposal(summary: str, reasons: list[TaskReason]) -> str:
        """Simpan rencana resmi untuk ditinjau supervisor, dengan alasan untuk setiap tugas."""

        def write(db, state):
            tasks = fresh_plan(db, state)
            for item in reasons:
                # LLM kadang mengirim satu alasan per barang; gabungkan supaya tidak tertimpa.
                task = _find(tasks, item.task)
                task.reason = " ".join(filter(None, (task.reason, item.reason)))[:MAX_REASON]
            proposal = proposals.create_proposal(
                db, ctx.organization_id, ctx.route_id, ctx.run_id, tasks, summary[:MAX_TEXT]
            )
            return {"proposal_id": str(proposal.id), "code": proposal.code, "tasks": len(tasks)}

        return finish("create_restock_proposal", write, summary)

    @tool
    def get_current_plan() -> str:
        """Rencana yang sedang direvisi."""
        return call("get_current_plan", lambda db, state: describe_plan(state, current_plan(db)[1]))

    @tool
    def submit_revision(
        base: Literal["current", "recalculated"], changes: list[TaskChange], summary: str
    ) -> str:
        """Simpan revisi rencana.

        base "current" memakai nomor tugas dari get_current_plan, "recalculated" memakai nomor
        tugas dari calculate_restock. Tugas yang tidak disebut di changes tidak berubah.
        """

        def write(db, state):
            proposal, tasks = current_plan(db)
            if base == "recalculated":
                tasks = fresh_plan(db, state)
            elif not changes:
                raise AppError(422, "NO_CHANGES", "Tidak ada perubahan.")
            tasks = _apply(state, tasks, changes)
            proposals.revise(db, ctx.organization_id, proposal, tasks, None, summary[:MAX_TEXT])
            return {"proposal_id": str(proposal.id), "revision": proposal.revision}

        return finish("submit_revision", write, summary)

    def finish(name, write, summary):
        result = call(name, write)
        if json.loads(result)["ok"]:
            ctx.done, ctx.summary = True, summary[:MAX_TEXT]
        return result

    if ctx.proposal_id:
        return [
            get_current_plan,
            get_warehouse_inventory,
            get_available_sales,
            calculate_restock,
            submit_revision,
        ]
    return [
        get_store_inventory,
        get_pending_requests,
        get_warehouse_inventory,
        get_available_sales,
        calculate_restock,
        create_restock_proposal,
    ]


def find_active_proposal(db: Session, route_id: uuid.UUID) -> Proposal | None:
    return db.scalar(
        select(Proposal).where(
            Proposal.route_id == route_id,
            Proposal.status.in_(("pending_approval", "approved", "needs_revision")),
        )
    )
