"""Baca kondisi stok lalu susun rencana per rute. Semua jumlah barang berasal dari sini."""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import Product, Store
from app.modules.agent.rules import Key, Need, allocate, plan_transfers
from app.modules.stores.service import build_inventories

WIB = timezone(timedelta(hours=7))
# PRD belum mengatur jadwal: usulkan besok pada jam ini, supervisor bisa mengubahnya.
WORK_START, WORK_END = time(9), time(17)

MOVING = text("""
    select a.type, a.status, a.source_store_id, a.destination_store_id, ai.product_id,
      ai.planned_qty as qty
    from assignments a join assignment_items ai on ai.assignment_id = a.id
    where a.type <> 'return_pickup' and a.status in ('assigned', 'shipped', 'arrived')
""")
OPEN_REQUESTS = text("""
    select ri.id as item_id, r.id as request_id, r.store_id, ri.product_id, r.created_at,
      ri.requested_qty - coalesce((
        select sum(ra.allocated_qty) from request_allocations ra
        join assignment_items ai on ai.id = ra.assignment_item_id
        join assignments a on a.id = ai.assignment_id
        where ra.request_item_id = ri.id and a.status <> 'failed'), 0) as qty
    from requests r join request_items ri on ri.request_id = r.id
    join stores s on s.id = r.store_id
    where r.rejected_at is null and s.organization_id = :org
    order by r.created_at, ri.id
""")
OPEN_RETURNS = text("""
    select r.id, r.store_id, r.product_id, r.qty, exists (
        select from assignments a where a.return_id = r.id and a.status <> 'failed') as scheduled
    from returns r join stores s on s.id = r.store_id
    where s.organization_id = :org and not exists (
      select from assignments a where a.return_id = r.id and a.status = 'picked_up')
    order by r.created_at, r.id
""")
ELIGIBLE_SALES = text("""
    select ss.store_id, u.id, u.name, u.route_id, (
        select count(*) from assignments a
        where a.sales_id = u.id and a.status in ('assigned', 'shipped')) as active_tasks
    from sales_store_assignments ss join users u on u.id = ss.sales_id
    where u.organization_id = :org and u.active and u.role = 'sales'
    order by active_tasks, u.name, u.id
""")
WAREHOUSE = text("""
    select w.product_id, w.on_hand, w.reserved from warehouse_inventory w
    join products p on p.id = w.product_id where p.organization_id = :org
""")
# Jatah rencana yang masih menunggu keputusan disisihkan supaya tidak ditawarkan dua kali.
ACTIVE_PLANS = text("""
    select p.route_id, t.type, i.product_id, i.qty
    from proposals p join routes r on r.id = p.route_id
    left join proposal_tasks t on t.proposal_id = p.id and t.revision = p.revision
    left join proposal_task_items i on i.task_id = t.id
    where p.status in ('pending_approval', 'approved', 'needs_revision')
      and r.organization_id = :org and p.route_id <> :route
""")


@dataclass
class TaskDraft:
    type: str
    sales_id: uuid.UUID
    items: dict[uuid.UUID, int]
    source_store_id: uuid.UUID | None = None
    destination_store_id: uuid.UUID | None = None
    return_id: uuid.UUID | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    reason: str | None = None

    def __post_init__(self):
        if self.scheduled_start is None:
            day = datetime.now(WIB).date() + timedelta(days=1)
            self.scheduled_start = datetime.combine(day, WORK_START, WIB)
            self.scheduled_end = datetime.combine(day, WORK_END, WIB)

    @property
    def store_ids(self) -> list[uuid.UUID]:
        return [id_ for id_ in (self.source_store_id, self.destination_store_id) if id_]


@dataclass
class State:
    stores: dict[uuid.UUID, Store]
    products: dict[uuid.UUID, Product]
    needs: dict[Key, Need]
    warehouse: dict[uuid.UUID, int]  # on_hand - reserved
    sales: dict[uuid.UUID, list]
    requests: list
    returns: dict[uuid.UUID, object] = field(default_factory=dict)

    def eligible(self, *store_ids: uuid.UUID) -> list:
        """Sales yang menangani semua toko ini, tugas aktif paling sedikit lebih dulu."""
        first, *rest = store_ids
        others = [{s.id for s in self.sales[id_]} for id_ in rest]
        return [s for s in self.sales[first] if all(s.id in ids for ids in others)]


def load_state(db: Session, organization_id: uuid.UUID) -> State:
    org = {"org": organization_id}
    stores = db.scalars(
        select(Store).where(Store.organization_id == organization_id, Store.active)
    ).all()
    incoming, outgoing = defaultdict(int), defaultdict(int)
    for row in db.execute(MOVING):
        incoming[row.destination_store_id, row.product_id] += row.qty
        if row.type == "transfer" and row.status == "assigned":
            outgoing[row.source_store_id, row.product_id] += row.qty
    requests = [row for row in db.execute(OPEN_REQUESTS, org) if row.qty > 0]
    wanted, oldest = defaultdict(int), {}
    for row in requests:
        wanted[row.store_id, row.product_id] += row.qty
        oldest.setdefault((row.store_id, row.product_id), row.created_at)
    returns = {row.id: row for row in db.execute(OPEN_RETURNS, org)}
    returning = defaultdict(int)
    for row in returns.values():
        returning[row.store_id, row.product_id] += row.qty
    sales = defaultdict(list)
    for row in db.execute(ELIGIBLE_SALES, org):
        sales[row.store_id].append(row)

    needs = {}
    for store, inventory in zip(stores, build_inventories(db, stores), strict=True):
        for item in inventory.items:
            key = store.id, item.product.id
            seen = item.latest_observation
            needs[key] = Need(
                store_id=store.id,
                product_id=item.product.id,
                route_id=store.route_id,
                recorded_qty=item.recorded_qty,
                observed_qty=seen.actual_qty if seen and not seen.is_stale else None,
                incoming_qty=incoming[key],
                outgoing_qty=outgoing[key],
                return_qty=returning[key],
                reorder_point=item.reorder_point,
                target_stock=item.target_stock,
                request_need=wanted[key],
                oldest_request=oldest.get(key),
            )
    products = db.scalars(select(Product).where(Product.organization_id == organization_id))
    return State(
        stores={store.id: store for store in stores},
        products={product.id: product for product in products},
        needs=needs,
        warehouse={r.product_id: r.on_hand - r.reserved for r in db.execute(WAREHOUSE, org)},
        sales=sales,
        requests=requests,
        returns=returns,
    )


def build_plan(db: Session, state: State, organization_id, route_id: uuid.UUID) -> list[TaskDraft]:
    """Susun tugas untuk satu rute; toko di rute lain tetap ikut bersaing atas stok gudang."""
    available, busy = dict(state.warehouse), set()
    for row in db.execute(ACTIVE_PLANS, {"org": organization_id, "route": route_id}):
        busy.add(row.route_id)
        if row.type == "delivery" and row.product_id in available:
            available[row.product_id] -= row.qty

    # Toko tanpa rute atau tanpa sales tidak bisa dilayani, jadi tidak memakan jatah gudang.
    needs = [
        n
        for n in state.needs.values()
        if n.route_id and n.route_id not in busy and state.sales.get(n.store_id)
    ]
    allocated = allocate(needs, available)
    here = sorted((n for n in needs if n.route_id == route_id), key=lambda n: n.priority)

    def pick(*store_ids):
        best = state.eligible(*store_ids)
        fewest = [s for s in best if s.active_tasks == best[0].active_tasks]
        return next((s for s in fewest if s.route_id == route_id), fewest[0]).id

    deliveries, transfers = {}, {}
    for need in here:
        if qty := allocated.get((need.store_id, need.product_id)):
            deliveries.setdefault(need.store_id, {})[need.product_id] = qty
    for source, need, qty in plan_transfers(here, allocated, lambda a, b: state.eligible(a, b)):
        pair = source.store_id, need.store_id
        transfers.setdefault(pair, {})[need.product_id] = qty

    tasks = [
        TaskDraft("delivery", pick(store), items, destination_store_id=store)
        for store, items in deliveries.items()
    ]
    tasks += [
        TaskDraft("transfer", pick(a, b), items, source_store_id=a, destination_store_id=b)
        for (a, b), items in transfers.items()
    ]
    for row in state.returns.values():
        store = state.stores.get(row.store_id)
        if store and store.route_id == route_id and not row.scheduled and state.sales.get(store.id):
            items = {row.product_id: row.qty}
            tasks.append(
                TaskDraft(
                    "return_pickup",
                    pick(store.id),
                    items,
                    source_store_id=store.id,
                    return_id=row.id,
                )
            )
    return tasks


def build_findings(state: State, route_id: uuid.UUID, tasks: list[TaskDraft]) -> list[dict]:
    """Temuan untuk layar AI Agent Recap; dihitung dari data, bukan ditulis LLM."""

    def finding(type_, store_id, title, recommendation, units):
        store = state.stores[store_id]
        return {
            "type": type_,
            "store": {"id": str(store.id), "name": store.name},
            "title": title,
            "recommendation": recommendation,
            "units": units,
        }

    by_store = defaultdict(list)
    for need in sorted(state.needs.values(), key=lambda n: n.priority):
        if need.route_id == route_id and need.desired_qty:
            by_store[need.store_id].append(need)
    result = []
    for store_id, needs in by_store.items():
        desired = sum(n.desired_qty for n in needs)
        served = [t for t in tasks if t.destination_store_id == store_id]
        sent = sum(sum(t.items.values()) for t in served if t.type == "delivery")
        missing = desired - sum(sum(t.items.values()) for t in served)
        level = needs[0].priority[0]
        parts = [f"Isi ulang {sent} unit"] if sent else []
        parts += [f"{missing} unit belum terpenuhi"] if missing else []
        if parts:
            title = ("Stok habis", "Stok menipis", "Permintaan toko")[level]
            result.append(finding("low_stock", store_id, title, ", ".join(parts), sent or missing))
    for task in tasks:
        units = sum(task.items.values())
        if task.type == "transfer":
            source = state.stores[task.source_store_id].name
            result.append(
                finding(
                    "redistribution",
                    task.destination_store_id,
                    "Bisa dipenuhi toko lain",
                    f"Ambil {units} unit dari {source}",
                    units,
                )
            )
        elif task.type == "return_pickup":
            result.append(
                finding(
                    "return_ready",
                    task.source_store_id,
                    "Retur siap dijemput",
                    f"Jemput {units} unit",
                    units,
                )
            )
    return result
