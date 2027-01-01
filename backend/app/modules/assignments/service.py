import uuid
from collections.abc import Sequence
from datetime import date, datetime

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.audit import log_event
from app.core.errors import AppError, forbidden, not_found
from app.core.stock import move_stock
from app.models import Assignment, AssignmentItem, ProposalTask, Store, User
from app.modules.agent.planner import WIB
from app.modules.assignments.schemas import (
    AssignmentItemOut,
    AssignmentOut,
    AssignmentStatus,
    CountIn,
    TaskType,
)
from app.modules.stores.service import accessible_stores, get_own_store

# Tugas yang masih menunggu tindakan sales; arrived tinggal menunggu konfirmasi toko.
WAITING_FOR_SALES = ("assigned", "shipped")
FINISHED_BY_SALES = ("arrived", "received", "received_with_discrepancy", "picked_up")


def visible_assignments(user: User) -> Select[tuple[Assignment]]:
    """Tugas yang boleh dilihat pengguna ini."""
    query = select(Assignment)
    if user.role == "sales":
        return query.where(Assignment.sales_id == user.id)
    if user.role == "store":
        mine = accessible_stores(user).with_only_columns(Store.id)
        return query.where(
            or_(Assignment.source_store_id.in_(mine), Assignment.destination_store_id.in_(mine))
        )
    colleagues = select(User.id).where(User.organization_id == user.organization_id)
    return query.where(Assignment.sales_id.in_(colleagues))


def _on(moment, day: date):
    """Kalender WIB, bukan UTC."""
    return func.date(func.timezone("Asia/Jakarta", moment)) == day


def scheduled_on(day: date):
    return _on(Assignment.scheduled_start, day)


def worked_on(day: date):
    """Hari sales menuntaskan tugas; tugas yang belum tuntas memakai hari jadwalnya."""
    ended = func.coalesce(
        Assignment.arrived_at,
        Assignment.completed_at,
        Assignment.failed_at,
        Assignment.scheduled_start,
    )
    return _on(ended, day)


def today() -> date:
    return datetime.now(WIB).date()


def build_assignments(
    db: Session, query: Select[tuple[Assignment]], limit: int | None = None
) -> list[AssignmentOut]:
    rows: Sequence[Assignment] = db.scalars(
        query.options(
            joinedload(Assignment.task).joinedload(ProposalTask.proposal),
            joinedload(Assignment.sales),
            joinedload(Assignment.source_store),
            joinedload(Assignment.destination_store),
            joinedload(Assignment.return_request),
            selectinload(Assignment.items).joinedload(AssignmentItem.product),
        )
        .limit(limit)
        .execution_options(populate_existing=True)
    ).all()
    computed = {"proposal_id", "proposal_code", "total_units", "items"}
    fields = set(AssignmentOut.model_fields) - computed
    return [
        AssignmentOut.model_validate(
            {name: getattr(row, name) for name in fields}
            | {
                "proposal_id": row.task.proposal_id,
                "proposal_code": row.task.proposal.code,
                "total_units": sum(item.planned_qty for item in row.items),
                "items": [
                    AssignmentItemOut.model_validate(item)
                    for item in sorted(row.items, key=lambda item: item.product.name)
                ],
            }
        )
        for row in rows
    ]


def list_assignments(
    db: Session,
    user: User,
    status: AssignmentStatus | None,
    type_: TaskType | None,
    day: date | None,
) -> list[AssignmentOut]:
    query = visible_assignments(user)
    if status:
        query = query.where(Assignment.status == status)
    if type_:
        query = query.where(Assignment.type == type_)
    if day:
        query = query.where(scheduled_on(day))
    return build_assignments(
        db, query.order_by(Assignment.scheduled_start.desc(), Assignment.number.desc())
    )


def get_assignment(db: Session, user: User, assignment_id: uuid.UUID) -> AssignmentOut:
    found = build_assignments(db, visible_assignments(user).where(Assignment.id == assignment_id))
    if not found:
        raise not_found("Tugas tidak ditemukan.")
    return found[0]


def _lock(db: Session, user: User, assignment_id: uuid.UUID) -> Assignment:
    """Kunci tugas supaya klik ganda dan perangkat lain mengantre di sini."""
    row = db.scalar(
        visible_assignments(user)
        .where(Assignment.id == assignment_id)
        .options(selectinload(Assignment.items).joinedload(AssignmentItem.product))
        .with_for_update(of=Assignment)
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise not_found("Tugas tidak ditemukan.")
    return row


def _require(row: Assignment, status: str, message: str) -> None:
    if row.status != status:
        raise AppError(409, "INVALID_STATUS", message, {"status": row.status})


def _require_type(row: Assignment, pickup: bool) -> None:
    if (row.type == "return_pickup") != pickup:
        message = (
            "Tindakan ini hanya untuk penjemputan retur."
            if pickup
            else "Penjemputan retur memakai konfirmasi pengambilan."
        )
        raise AppError(422, "INVALID_TASK", message)


def _items(row: Assignment) -> list[AssignmentItem]:
    # Urutan tetap: dua transaksi yang mengunci produk sama tidak saling menunggu.
    return sorted(row.items, key=lambda item: item.product_id)


def _count(row: Assignment, body: CountIn) -> dict[uuid.UUID, int]:
    counted = {item.product_id: item.qty for item in body.items}
    planned = {item.product_id: item.planned_qty for item in row.items}
    if counted.keys() != planned.keys():
        raise AppError(
            422,
            "INVALID_PRODUCT",
            "Hitungan harus memuat semua produk tugas ini, tidak kurang dan tidak lebih.",
            {"product_ids": sorted(map(str, counted.keys() ^ planned.keys()))},
        )
    if over := [str(id_) for id_, qty in counted.items() if qty > planned[id_]]:
        raise AppError(
            422,
            "INVALID_QUANTITY",
            "Jumlah melebihi yang ditugaskan.",
            {"product_ids": over},
        )
    return counted


def _is_repeat(row: Assignment, column: str, counted: dict, note: str | None, saved: str | None):
    """Panggilan ulang karena koneksi putus: isinya harus sama dengan yang sudah tersimpan."""
    return note == saved and all(
        getattr(item, column) == counted[item.product_id] for item in row.items
    )


def _log(db: Session, user: User, row: Assignment, event: str, title: str, text: str) -> None:
    log_event(
        db,
        user,
        row,
        event,
        title=title,
        description=f"{row.store.name} · {text}",
        sales_id=row.sales_id,
    )


def _saved(db: Session, user: User, row: Assignment) -> AssignmentOut:
    db.flush()
    return get_assignment(db, user, row.id)


def ship(db: Session, user: User, assignment_id: uuid.UUID) -> AssignmentOut:
    row = _lock(db, user, assignment_id)
    _require_type(row, pickup=False)
    if row.shipped_at and row.status != "failed":
        return _saved(db, user, row)
    _require(row, "assigned", "Tugas ini tidak bisa diantar lagi.")
    for item in _items(row):
        qty, name = item.planned_qty, item.product.name
        ref = {"assignment_id": row.id}
        if row.type == "delivery":
            move_stock(
                db,
                user,
                "ship",
                item.product_id,
                on_hand=-qty,
                reserved=-qty,
                shortage=f"Stok gudang {name} tidak cukup.",
                **ref,
            )
        else:
            move_stock(
                db,
                user,
                "ship",
                item.product_id,
                store_id=row.source_store_id,
                on_hand=-qty,
                shortage=f"Stok {name} di toko asal tidak cukup.",
                **ref,
            )
        item.shipped_qty = qty
    for item in _items(row):
        move_stock(
            db,
            user,
            "ship",
            item.product_id,
            sales_id=row.sales_id,
            on_hand=item.planned_qty,
            assignment_id=row.id,
        )
    row.status = "shipped"
    row.shipped_at = func.now()
    units = sum(item.planned_qty for item in row.items)
    _log(db, user, row, "shipped", "Barang diantar", f"{units} unit")
    return _saved(db, user, row)


def deliver(db: Session, user: User, assignment_id: uuid.UUID, body: CountIn) -> AssignmentOut:
    row = _lock(db, user, assignment_id)
    _require_type(row, pickup=False)
    counted = _count(row, body)
    if row.arrived_at and _is_repeat(row, "handled_qty", counted, body.note, row.sales_note):
        return _saved(db, user, row)
    _require(row, "shipped", "Tugas ini belum diantar atau penyerahannya sudah dicatat.")
    for item in row.items:
        item.handled_qty = counted[item.product_id]
    row.status = "arrived"
    row.arrived_at = func.now()
    row.sales_note = body.note
    _log(db, user, row, "arrived", "Barang diserahkan", f"{sum(counted.values())} unit")
    return _saved(db, user, row)


def receive(db: Session, user: User, assignment_id: uuid.UUID, body: CountIn) -> AssignmentOut:
    """Hanya jumlah yang diterima yang pindah; selisihnya tetap tercatat dibawa sales."""
    row = _lock(db, user, assignment_id)
    if row.destination_store_id != get_own_store(db, user).id:
        raise forbidden("Hanya toko tujuan yang bisa mengonfirmasi penerimaan.")
    counted = _count(row, body)
    if row.received_by and _is_repeat(row, "received_qty", counted, body.note, row.receiver_note):
        return _saved(db, user, row)
    _require(row, "arrived", "Barang belum diserahkan sales atau penerimaannya sudah dicatat.")
    for item in _items(row):
        if qty := counted[item.product_id]:
            move_stock(
                db,
                user,
                "receive",
                item.product_id,
                store_id=row.destination_store_id,
                on_hand=qty,
                assignment_id=row.id,
            )
    for item in _items(row):
        item.received_qty = qty = counted[item.product_id]
        if qty:
            move_stock(
                db,
                user,
                "receive",
                item.product_id,
                sales_id=row.sales_id,
                on_hand=-qty,
                assignment_id=row.id,
                shortage=f"Stok bawaan sales untuk {item.product.name} tercatat kurang dari "
                "jumlah ini. Minta sales melaporkan ulang stok bawaannya.",
            )
    missing = sum(item.shipped_qty - counted[item.product_id] for item in row.items)
    row.status = "received_with_discrepancy" if missing else "received"
    row.completed_at = func.now()
    row.received_by = user.id
    row.receiver_note = body.note
    text = f"{sum(counted.values())} unit"
    if missing:
        text += f", selisih {missing}"
    title = "Diterima dengan selisih" if missing else "Barang diterima"
    _log(db, user, row, row.status, title, text)
    return _saved(db, user, row)


def pickup(db: Session, user: User, assignment_id: uuid.UUID, body: CountIn) -> AssignmentOut:
    row = _lock(db, user, assignment_id)
    _require_type(row, pickup=True)
    counted = _count(row, body)
    if row.completed_at and _is_repeat(row, "handled_qty", counted, body.note, row.sales_note):
        return _saved(db, user, row)
    _require(row, "assigned", "Retur ini sudah diambil atau tugasnya gagal.")
    if not any(counted.values()):
        raise AppError(
            422, "INVALID_QUANTITY", "Tidak ada barang yang diambil. Laporkan tugas gagal."
        )
    # Gudang dulu, baru toko: urutan kunci yang sama dengan approval rencana.
    for item in _items(row):
        item.handled_qty = qty = counted[item.product_id]
        if qty:
            ref = {"assignment_id": row.id}
            move_stock(db, user, "return_pickup", item.product_id, returned=qty, **ref)
            move_stock(
                db,
                user,
                "return_pickup",
                item.product_id,
                store_id=row.source_store_id,
                on_hand=-qty,
                shortage=f"Stok {item.product.name} di toko kurang dari jumlah ini.",
                **ref,
            )
    row.status = "picked_up"
    row.completed_at = func.now()
    row.sales_note = body.note
    _log(db, user, row, "picked_up", "Retur diambil", f"{sum(counted.values())} unit")
    return _saved(db, user, row)


def fail(
    db: Session, user: User, assignment_id: uuid.UUID, reason: str
) -> tuple[AssignmentOut, uuid.UUID | None]:
    """Kembalikan tugas dan rute yang perlu direncanakan ulang (None bila panggilan ulang)."""
    row = _lock(db, user, assignment_id)
    if row.status == "failed" and row.failure_reason == reason:
        return _saved(db, user, row), None
    if row.status not in WAITING_FOR_SALES:
        raise AppError(
            409,
            "INVALID_STATUS",
            "Tugas ini sudah selesai atau sudah dilaporkan gagal.",
            {"status": row.status},
        )
    # Bila sudah diantar, barangnya memang masih dibawa sales, jadi stok bawaan tidak diubah.
    if row.type == "delivery" and row.status == "assigned":
        for item in _items(row):
            move_stock(
                db,
                user,
                "release",
                item.product_id,
                reserved=-item.planned_qty,
                assignment_id=row.id,
            )
    row.status = "failed"
    row.failed_at = func.now()
    row.failure_reason = reason
    _log(db, user, row, "failed", "Tugas gagal", reason)
    result = _saved(db, user, row)
    return result, row.task.proposal.route_id


def review_discrepancy(
    db: Session, user: User, assignment_id: uuid.UUID, note: str
) -> AssignmentOut:
    row = _lock(db, user, assignment_id)
    _require(row, "received_with_discrepancy", "Tugas ini tidak punya selisih penerimaan.")
    if row.discrepancy_reviewed_at:
        if row.discrepancy_note == note:
            return _saved(db, user, row)
        raise AppError(409, "ALREADY_REVIEWED", "Selisih ini sudah ditinjau.")
    row.discrepancy_reviewed_by = user.id
    row.discrepancy_reviewed_at = func.now()
    row.discrepancy_note = note
    _log(db, user, row, "discrepancy_reviewed", "Selisih ditinjau", note)
    return _saved(db, user, row)
