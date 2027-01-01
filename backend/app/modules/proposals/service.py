import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import Select, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.audit import log_event
from app.core.errors import AppError, not_found
from app.models import (
    Assignment,
    Proposal,
    ProposalRevision,
    ProposalTask,
    ProposalTaskItem,
    Route,
    StoreInventory,
    User,
)
from app.modules.agent.planner import WIB, State, TaskDraft, load_state
from app.modules.proposals.schemas import (
    ProposalOut,
    ProposalPatchIn,
    ProposalStatus,
    ProposalTaskOut,
    TaskItemOut,
)
from app.modules.stores.schemas import ProductRef

OPEN = ("pending_approval", "needs_revision")
Problem = tuple[str, str]  # (kode error, pesan)


def _query() -> Select[tuple[Proposal]]:
    return select(Proposal).options(joinedload(Proposal.route))


def _tasks(db: Session, proposals: Sequence[Proposal]) -> dict[uuid.UUID, list[ProposalTask]]:
    """Tugas pada revisi aktif setiap rencana."""
    rows = db.scalars(
        select(ProposalTask)
        .join(Proposal, Proposal.id == ProposalTask.proposal_id)
        .where(
            Proposal.id.in_([p.id for p in proposals]),
            ProposalTask.revision == Proposal.revision,
        )
        .options(
            joinedload(ProposalTask.sales),
            joinedload(ProposalTask.source_store),
            joinedload(ProposalTask.destination_store),
            selectinload(ProposalTask.items).joinedload(ProposalTaskItem.product),
        )
        .order_by(ProposalTask.position)
    )
    result = defaultdict(list)
    for task in rows:
        result[task.proposal_id].append(task)
    return result


REQUEST_IDS = text("""
    select pr.proposal_id, pr.request_id from proposal_requests pr
    join proposals p on p.id = pr.proposal_id and p.revision = pr.revision
    where p.id = any(:ids) order by pr.request_id
""")


def build_proposals(db: Session, proposals: Sequence[Proposal]) -> list[ProposalOut]:
    if not proposals:
        return []
    tasks = _tasks(db, proposals)
    requests = defaultdict(list)
    for proposal_id, request_id in db.execute(REQUEST_IDS, {"ids": [p.id for p in proposals]}):
        requests[proposal_id].append(request_id)
    task_ids = [task.id for rows in tasks.values() for task in rows]
    assignments = dict(
        db.execute(
            select(Assignment.proposal_task_id, Assignment.id).where(
                Assignment.proposal_task_id.in_(task_ids)
            )
        ).all()
    )

    # Persetujuan memeriksa ulang data; hasil yang sama ditampilkan sebelum supervisor memutuskan.
    pending = [p for p in proposals if p.status == "pending_approval"]
    state = load_state(db, pending[0].route.organization_id) if pending else None
    blockers = {p.id: [m for _, m in find_blockers(state, tasks[p.id])] for p in pending}

    def task_out(task: ProposalTask) -> ProposalTaskOut:
        return ProposalTaskOut(
            id=task.id,
            type=task.type,
            source_store=task.source_store,
            destination_store=task.destination_store,
            sales=task.sales,
            scheduled_start=task.scheduled_start,
            scheduled_end=task.scheduled_end,
            total_units=sum(item.qty for item in task.items),
            reason=task.reason,
            items=[
                TaskItemOut(
                    product=ProductRef.model_validate(item.product),
                    desired_qty=item.desired_qty,
                    qty=item.qty,
                    unmet_qty=max(0, item.desired_qty - item.qty),
                    evidence=item.evidence or None,
                )
                for item in sorted(task.items, key=lambda item: item.product.name)
            ],
            return_id=task.return_id,
            assignment_id=assignments.get(task.id),
        )

    fields = set(ProposalOut.model_fields) - {"tasks", "request_ids", "blockers"}
    return [
        ProposalOut.model_validate(
            {name: getattr(p, name) for name in fields}
            | {
                "tasks": [task_out(t) for t in tasks[p.id]],
                "request_ids": requests[p.id],
                "blockers": blockers.get(p.id, []),
            }
        )
        for p in proposals
    ]


def _in_organization(organization_id: uuid.UUID) -> Select[tuple[Proposal]]:
    routes = select(Route.id).where(Route.organization_id == organization_id)
    return _query().where(Proposal.route_id.in_(routes))


def list_proposals(db: Session, user: User, status: ProposalStatus | None) -> list[ProposalOut]:
    query = _in_organization(user.organization_id)
    if status:
        query = query.where(Proposal.status == status)
    return build_proposals(db, db.scalars(query.order_by(Proposal.number.desc())).all())


def get_proposal(db: Session, user: User, proposal_id: uuid.UUID) -> ProposalOut:
    proposal = db.scalar(_in_organization(user.organization_id).where(Proposal.id == proposal_id))
    if proposal is None:
        raise not_found("Rencana tidak ditemukan.")
    return build_proposals(db, [proposal])[0]


def lock_proposal(
    db: Session, organization_id: uuid.UUID, proposal_id: uuid.UUID, revision: int
) -> Proposal:
    proposal = db.scalar(
        _in_organization(organization_id)
        .where(Proposal.id == proposal_id)
        .with_for_update(of=Proposal)
        .execution_options(populate_existing=True)
    )
    if proposal is None:
        raise not_found("Rencana tidak ditemukan.")
    if proposal.revision != revision:
        raise AppError(
            409,
            "STALE_VERSION",
            "Rencana sudah berubah. Muat ulang lalu tinjau revisi terbaru.",
            {"current_revision": proposal.revision},
        )
    return proposal


def _require_open(proposal: Proposal) -> None:
    if proposal.status not in OPEN:
        code = "ALREADY_EXECUTED" if proposal.status == "executed" else "INVALID_STATUS"
        raise AppError(409, code, "Rencana ini sudah diputuskan.", {"status": proposal.status})


def _draft(task: ProposalTask) -> TaskDraft:
    return TaskDraft(
        type=task.type,
        sales_id=task.sales_id,
        items={item.product_id: item.qty for item in task.items},
        source_store_id=task.source_store_id,
        destination_store_id=task.destination_store_id,
        return_id=task.return_id,
        scheduled_start=task.scheduled_start,
        scheduled_end=task.scheduled_end,
        reason=task.reason,
    )


def to_drafts(db: Session, proposal: Proposal) -> list[tuple[uuid.UUID, TaskDraft]]:
    return [(task.id, _draft(task)) for task in _tasks(db, [proposal])[proposal.id]]


def find_problems(state: State, drafts: Sequence[TaskDraft]) -> list[Problem]:
    """Alasan rencana tidak bisa dijalankan dengan kondisi saat ini."""
    out: list[Problem] = []
    from_warehouse, from_store = defaultdict(int), defaultdict(int)
    for task in drafts:
        if any(id_ not in state.stores for id_ in task.store_ids):
            out.append(("PROPOSAL_OUTDATED", "Ada toko yang sudah tidak aktif."))
            continue
        names = " ke ".join(state.stores[id_].name for id_ in task.store_ids)
        if task.sales_id not in {s.id for s in state.eligible(*task.store_ids)}:
            out.append(("INVALID_SALES", f"Sales yang dipilih tidak menangani {names}."))
        if task.scheduled_end <= task.scheduled_start:
            out.append(("INVALID_SCHEDULE", f"Jam selesai tugas {names} harus setelah jam mulai."))
        elif task.scheduled_end <= datetime.now(WIB):
            out.append(("INVALID_SCHEDULE", f"Jadwal tugas {names} sudah lewat."))
        if task.type == "return_pickup":
            row = state.returns.get(task.return_id)
            if row is None or row.scheduled:
                out.append(("PROPOSAL_OUTDATED", f"Retur {names} sudah ditangani."))
            elif state.needs[row.store_id, row.product_id].recorded_qty < row.qty:
                out.append(("INSUFFICIENT_STOCK", f"Stok {names} kurang dari jumlah retur."))
            continue
        for product_id, qty in task.items.items():
            if any((id_, product_id) not in state.needs for id_ in task.store_ids):
                out.append(("INVALID_PRODUCT", f"Ada produk yang tidak dititipkan di {names}."))
            elif task.type == "delivery":
                from_warehouse[product_id] += qty
            else:
                from_store[task.source_store_id, product_id] += qty
    for product_id, qty in from_warehouse.items():
        if qty > (left := state.warehouse.get(product_id, 0)):
            name = state.products[product_id].name
            out.append(("INSUFFICIENT_STOCK", f"{name}: butuh {qty}, tersedia di gudang {left}."))
    for (store_id, product_id), qty in from_store.items():
        if qty > (left := state.needs[store_id, product_id].movable_qty):
            name, store = state.products[product_id].name, state.stores[store_id].name
            out.append(("INSUFFICIENT_STOCK", f"{name}: butuh {qty}, tersedia di {store} {left}."))
    return out


def find_blockers(state: State, tasks: Sequence[ProposalTask]) -> list[Problem]:
    """Alasan rencana tersimpan tidak bisa disetujui, termasuk kebutuhan toko yang berubah."""
    problems = find_problems(state, [_draft(task) for task in tasks])
    for task in tasks:
        for item in task.items:
            need = state.needs.get((task.destination_store_id, item.product_id))
            if need and need.desired_qty != item.evidence.get("need_qty"):
                message = (
                    f"Kebutuhan {item.product.name} di {task.destination_store.name} berubah "
                    f"menjadi {need.desired_qty} unit."
                )
                problems.append(("PROPOSAL_OUTDATED", message))
    return problems


def _write_revision(
    db: Session,
    state: State,
    proposal: Proposal,
    drafts: Sequence[TaskDraft],
    user: User | None,
    reason: str | None,
) -> None:
    """Simpan tugas untuk proposal.revision beserta snapshot data yang mendasarinya."""
    if not drafts:
        raise AppError(422, "EMPTY_PLAN", "Rencana harus punya minimal satu tugas.")
    if problems := find_problems(state, drafts):
        code, message = problems[0]
        status = 409 if code in {"INSUFFICIENT_STOCK", "PROPOSAL_OUTDATED"} else 422
        raise AppError(status, code, message, [m for _, m in problems])

    revision = {"proposal_id": proposal.id, "revision": proposal.revision}
    db.add(
        ProposalRevision(
            **revision,
            created_by=user.id if user else None,
            created_by_type="user" if user else "agent",
            reason=reason,
        )
    )
    db.flush()
    remaining = {key: need.desired_qty for key, need in state.needs.items()}
    served = set()
    for position, draft in enumerate(drafts, start=1):
        task = ProposalTask(
            id=uuid.uuid4(),
            **revision,
            position=position,
            type=draft.type,
            sales_id=draft.sales_id,
            source_store_id=draft.source_store_id,
            destination_store_id=draft.destination_store_id,
            return_id=draft.return_id,
            scheduled_start=draft.scheduled_start,
            scheduled_end=draft.scheduled_end,
            reason=draft.reason,
        )
        db.add(task)
        db.flush()
        for product_id, qty in draft.items.items():
            desired, evidence = qty, {}
            if draft.type != "return_pickup":
                key = draft.destination_store_id, product_id
                served.add(key)
                desired = max(0, remaining[key])
                remaining[key] -= qty
                need = state.needs[key]
                source = draft.source_store_id
                evidence = {
                    "recorded_qty": need.recorded_qty,
                    "observed_qty": need.observed_qty,
                    "is_provisional": need.observed_qty is not None,
                    "incoming_qty": need.incoming_qty,
                    "reorder_point": need.reorder_point,
                    "target_stock": need.target_stock,
                    "request_need": need.request_need,
                    "source_available": state.needs[source, product_id].movable_qty
                    if source
                    else state.warehouse.get(product_id, 0),
                    # Pembanding saat approve; tidak ikut dikirim ke mobile.
                    "need_qty": need.desired_qty,
                }
            db.add(
                ProposalTaskItem(
                    task_id=task.id,
                    product_id=product_id,
                    desired_qty=desired,
                    qty=qty,
                    evidence=evidence,
                )
            )
    covered = {r.request_id for r in state.requests if (r.store_id, r.product_id) in served}
    if covered:
        db.execute(
            text("insert into proposal_requests values (:proposal_id, :revision, :request_id)"),
            [revision | {"request_id": id_} for id_ in covered],
        )
    proposal.plan_date = min(d.scheduled_start for d in drafts).astimezone(WIB).date()
    db.flush()


def _summary(proposal: Proposal, drafts: Sequence[TaskDraft]) -> str:
    units = sum(sum(d.items.values()) for d in drafts)
    return f"{proposal.route.name} · {len(drafts)} tugas · {units} unit"


def create_proposal(
    db: Session,
    organization_id: uuid.UUID,
    route_id: uuid.UUID,
    run_id: uuid.UUID,
    drafts: Sequence[TaskDraft],
    reason: str,
) -> Proposal:
    """Simpan rencana dari agent. Satu rute hanya boleh punya satu rencana aktif."""
    proposal_id = db.scalar(
        insert(Proposal)
        .values(
            id=uuid.uuid4(),
            route_id=route_id,
            run_id=run_id,
            plan_date=func.current_date(),
        )
        .on_conflict_do_nothing()
        .returning(Proposal.id)
    )
    if proposal_id is None:
        raise AppError(409, "ACTIVE_PLAN_EXISTS", "Rute ini masih punya rencana yang aktif.")
    proposal = db.scalars(_query().where(Proposal.id == proposal_id)).one()
    _write_revision(db, load_state(db, organization_id), proposal, drafts, None, reason)
    log_event(
        db,
        None,
        proposal,
        "proposed",
        title="Rencana AI dibuat",
        description=_summary(proposal, drafts),
        organization_id=organization_id,
        actor_type="agent",
    )
    return proposal


def revise(
    db: Session,
    organization_id: uuid.UUID,
    proposal: Proposal,
    drafts: Sequence[TaskDraft],
    user: User | None,
    reason: str | None = None,
) -> None:
    """Buat revisi baru yang menunggu persetujuan; persetujuan lama tidak berlaku lagi."""
    _require_open(proposal)
    proposal.revision += 1
    proposal.status = "pending_approval"
    proposal.failure_code = None
    proposal.updated_at = func.now()
    db.flush()
    _write_revision(db, load_state(db, organization_id), proposal, drafts, user, reason)
    log_event(
        db,
        user,
        proposal,
        "revised",
        title="Rencana direvisi",
        description=f"Revisi {proposal.revision} · {_summary(proposal, drafts)}",
        organization_id=organization_id,
        actor_type="user" if user else "agent",
    )


def update_proposal(
    db: Session, user: User, proposal_id: uuid.UUID, body: ProposalPatchIn
) -> ProposalOut:
    proposal = lock_proposal(db, user.organization_id, proposal_id, body.revision)
    _require_open(proposal)
    drafts = to_drafts(db, proposal)
    by_id = dict(drafts)
    for patch in body.tasks:
        draft = by_id.get(patch.task_id)
        if draft is None:
            raise AppError(422, "INVALID_TASK", "Ada tugas yang bukan bagian dari revisi ini.")
        if patch.items:
            if draft.type == "return_pickup":
                raise AppError(422, "INVALID_TASK", "Jumlah penjemputan retur tidak bisa diubah.")
            draft.items = {item.product_id: item.qty for item in patch.items}
            # Alasan lama menyebut jumlah yang sudah tidak berlaku.
            draft.reason = "Jumlah diubah oleh supervisor."
        draft.sales_id = patch.sales_id or draft.sales_id
        draft.scheduled_start = patch.scheduled_start or draft.scheduled_start
        draft.scheduled_end = patch.scheduled_end or draft.scheduled_end
    revise(db, user.organization_id, proposal, list(by_id.values()), user)
    return build_proposals(db, [proposal])[0]


def reject_proposal(
    db: Session, user: User, proposal_id: uuid.UUID, revision: int, note: str
) -> ProposalOut:
    proposal = lock_proposal(db, user.organization_id, proposal_id, revision)
    if proposal.status != "rejected":
        _require_open(proposal)
        proposal.status = "rejected"
        proposal.rejected_by = user.id
        proposal.rejected_at = proposal.updated_at = func.now()
        proposal.decision_note = note
        log_event(
            db,
            user,
            proposal,
            "rejected",
            title="Rencana ditolak",
            description=f"{proposal.route.name} · {note}",
        )
        db.flush()
        db.refresh(proposal)
    return build_proposals(db, [proposal])[0]


def request_revision(
    db: Session, user: User, proposal_id: uuid.UUID, revision: int, note: str
) -> Proposal:
    proposal = lock_proposal(db, user.organization_id, proposal_id, revision)
    _require_open(proposal)
    proposal.status = "needs_revision"
    proposal.decision_note = note
    proposal.updated_at = func.now()
    log_event(
        db,
        user,
        proposal,
        "revision_requested",
        title="Revisi diminta",
        description=f"{proposal.route.name} · {note}",
    )
    db.flush()
    db.refresh(proposal)
    return proposal


LOCK_WAREHOUSE = text("""
    select 1 from warehouse_inventory where product_id = any(:products)
    order by product_id for update
""")


def approve_proposal(
    db: Session, user: User, proposal_id: uuid.UUID, revision: int
) -> tuple[ProposalOut, list[Problem]]:
    """Setujui dan eksekusi dalam satu transaksi.

    Bila data sudah berubah, tidak ada yang dieksekusi: rencana menjadi needs_revision dan daftar
    masalahnya dikembalikan. Bukan exception, karena exception membatalkan perubahan status itu.
    """
    proposal = lock_proposal(db, user.organization_id, proposal_id, revision)
    if proposal.status == "executed":
        return build_proposals(db, [proposal])[0], []
    if proposal.status == "needs_revision":
        raise AppError(409, "NEEDS_REVISION", "Rencana ini harus direvisi sebelum disetujui.")
    _require_open(proposal)

    tasks = _tasks(db, [proposal])[proposal.id]
    db.execute(LOCK_WAREHOUSE, {"products": [i.product_id for t in tasks for i in t.items]})
    store_ids = {id_ for t in tasks for id_ in (t.source_store_id, t.destination_store_id) if id_}
    db.execute(
        select(StoreInventory.version)
        .where(StoreInventory.store_id.in_(store_ids))
        .order_by(StoreInventory.store_id, StoreInventory.product_id)
        .with_for_update()
    )
    state = load_state(db, user.organization_id)
    if problems := find_blockers(state, tasks):
        proposal.status = "needs_revision"
        proposal.failure_code = problems[0][0]
        proposal.updated_at = func.now()
        log_event(
            db,
            None,
            proposal,
            "execution_blocked",
            title="Eksekusi dibatalkan",
            description=f"{proposal.route.name} · {problems[0][1]}",
            organization_id=user.organization_id,
            actor_type="system",
        )
        db.flush()
        db.refresh(proposal)
        return build_proposals(db, [proposal])[0], problems

    proposal.status = "executed"
    proposal.approved_by = user.id
    proposal.approved_at = proposal.updated_at = func.now()
    proposal.approved_revision = proposal.revision
    log_event(
        db,
        user,
        proposal,
        "approved",
        title="Rencana disetujui",
        description=_summary(proposal, [draft for _, draft in to_drafts(db, proposal)]),
    )
    open_requests = [[row, row.qty] for row in state.requests]
    for task in tasks:
        _assign(db, user, task, open_requests)
    db.flush()
    db.refresh(proposal)
    return build_proposals(db, [proposal])[0], []


RESERVE = text("""
    update warehouse_inventory
    set reserved = reserved + :qty, version = version + 1, updated_at = now()
    where product_id = :product
""")
RESERVE_LEDGER = text("""
    insert into stock_movements (location, product_id, event_type, reserved_delta, assignment_id,
                                 actor_type, actor_id, idempotency_key)
    values ('warehouse', :product, 'reserve', :qty, :assignment, 'user', :actor, :key)
""")
ADD_ITEM = text("""
    insert into assignment_items (id, assignment_id, product_id, planned_qty)
    values (:id, :assignment, :product, :qty)
""")
ALLOCATE = text("insert into request_allocations values (:request_item, :item, :qty)")


def _assign(db: Session, user: User, task: ProposalTask, open_requests: list[list]) -> None:
    """Ubah satu tugas rencana menjadi penugasan sales dan reservasi stok gudang."""
    assignment = Assignment(
        id=uuid.uuid4(),
        proposal_task_id=task.id,
        type=task.type,
        sales_id=task.sales_id,
        source_store_id=task.source_store_id,
        destination_store_id=task.destination_store_id,
        return_id=task.return_id,
        scheduled_start=task.scheduled_start,
        scheduled_end=task.scheduled_end,
        status="assigned",
    )
    db.add(assignment)
    db.flush()
    for item in task.items:
        item_id = uuid.uuid4()
        params = {"assignment": assignment.id, "product": item.product_id, "qty": item.qty}
        db.execute(ADD_ITEM, params | {"id": item_id})
        if task.type == "delivery":
            db.execute(RESERVE, {"product": item.product_id, "qty": item.qty})
            key = f"reserve:{assignment.id}:{item.product_id}"
            db.execute(RESERVE_LEDGER, params | {"actor": user.id, "key": key})
        left = item.qty
        for entry in open_requests:
            row, unfulfilled = entry
            if (row.store_id, row.product_id) != (task.destination_store_id, item.product_id):
                continue
            # Request terlama dipenuhi lebih dulu.
            if (take := min(left, unfulfilled)) > 0:
                db.execute(ALLOCATE, {"request_item": row.item_id, "item": item_id, "qty": take})
                entry[1] -= take
                left -= take
    store = task.destination_store or task.source_store
    log_event(
        db,
        None,
        assignment,
        "assigned",
        title="Tugas baru",
        description=f"{store.name} · {sum(item.qty for item in task.items)} unit",
        organization_id=user.organization_id,
        actor_type="system",
        sales_id=task.sales_id,
    )
