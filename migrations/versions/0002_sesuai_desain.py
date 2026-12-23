"""Sesuaikan skema dengan desain FigCraft.

Rencana AI per rute dengan beberapa tugas, stok bawaan sales, retur, kunjungan, foto laporan,
jadwal tugas, dan nomor dokumen. Tabel usulan dan penugasan dibuat ulang; belum ada endpoint
yang mengisinya, dan migrasi berhenti bila ternyata sudah berisi data.
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

NEW_TABLES = [
    "routes",
    "sales_inventory",
    "store_visits",
    "returns",
    "stock_report_photos",
    "proposals",
    "proposal_revisions",
    "proposal_requests",
    "proposal_tasks",
    "proposal_task_items",
    "assignments",
    "assignment_items",
    "request_allocations",
]

GUARD = """
do $$ begin
  if exists (select from proposals) or exists (select from assignments) then
    raise exception 'Tabel proposals/assignments sudah berisi data; migrasi 0002 dihentikan.';
  end if;
end $$
"""

SCHEMA = """
alter table stock_movements drop constraint stock_movements_assignment_id_fkey;
drop table request_allocations, assignment_items, assignments,
  proposal_items, proposal_revisions, proposals;

alter table organizations
  add column area text not null default '',
  add column warehouse_name text not null default 'Gudang';

create table routes (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references organizations (id),
  name text not null,
  unique (organization_id, name)
);
alter table stores add column route_id uuid references routes (id);
alter table users add column route_id uuid references routes (id);
create index on stores (route_id);

-- Barang yang sedang dibawa sales, termasuk kiriman yang belum diterima toko.
create table sales_inventory (
  sales_id uuid not null references users (id),
  product_id uuid not null references products (id),
  recorded_qty integer not null check (recorded_qty >= 0),
  version integer not null default 1,
  updated_at timestamptz not null default now(),
  primary key (sales_id, product_id)
);

-- Barang retur dipisah supaya tidak ikut dialokasikan sebagai stok layak kirim.
alter table warehouse_inventory
  add column returned_qty integer not null default 0 check (returned_qty >= 0);

alter table requests add column number bigint generated always as identity unique;

create table store_visits (
  id uuid primary key default gen_random_uuid(),
  store_id uuid not null references stores (id),
  sales_id uuid not null references users (id),
  visited_at timestamptz not null,
  result text not null check (char_length(result) <= 500),
  note text check (char_length(note) <= 500),
  idempotency_key uuid not null,
  created_at timestamptz not null default now(),
  unique (sales_id, idempotency_key)
);
create index on store_visits (store_id, visited_at desc);
create index on store_visits (visited_at desc);

-- store_id kosong berarti laporan stok bawaan milik reporter.
alter table stock_reports
  add column number bigint generated always as identity unique,
  alter column store_id drop not null,
  drop constraint stock_reports_status_check,
  add constraint stock_reports_status_check
    check (status in ('pending', 'validated', 'revision_requested')),
  add constraint stock_reports_location_check check (store_id is not null or source = 'sales');

create table stock_report_photos (
  id uuid primary key default gen_random_uuid(),
  report_id uuid not null references stock_reports (id) on delete cascade,
  position smallint not null check (position between 1 and 3),
  content_type text not null check (content_type in ('image/jpeg', 'image/png', 'image/webp')),
  content bytea not null check (octet_length(content) <= 2097152),
  created_at timestamptz not null default now(),
  unique (report_id, position)
);

alter table agent_runs
  add column route_id uuid references routes (id),
  add column findings jsonb not null default '[]';

create table proposals (
  id uuid primary key default gen_random_uuid(),
  number bigint generated always as identity unique,
  route_id uuid not null references routes (id),
  run_id uuid references agent_runs (id),
  plan_date date not null,
  revision integer not null default 1 check (revision >= 1),
  status text not null default 'pending_approval'
    check (status in ('pending_approval', 'approved', 'executed', 'rejected',
                      'needs_revision', 'execution_failed', 'blocked')),
  approved_by uuid references users (id),
  approved_at timestamptz,
  approved_revision integer,
  rejected_by uuid references users (id),
  rejected_at timestamptz,
  decision_note text,
  failure_code text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check ((approved_by is null) = (approved_at is null)
     and (approved_by is null) = (approved_revision is null)),
  -- Approval hanya berlaku untuk revisi yang sedang aktif.
  check (status not in ('approved', 'executed')
     or (approved_revision is not null and approved_revision = revision))
);
create index on proposals (route_id, created_at desc);
-- Satu rencana aktif per rute supaya job berdekatan tidak membuat rencana ganda.
create unique index proposals_one_active_per_route on proposals (route_id)
  where status in ('pending_approval', 'approved', 'needs_revision');

create table proposal_revisions (
  proposal_id uuid not null references proposals (id) on delete cascade,
  revision integer not null check (revision >= 1),
  created_by uuid references users (id),
  created_by_type text not null check (created_by_type in ('agent', 'user')),
  reason text,
  created_at timestamptz not null default now(),
  primary key (proposal_id, revision),
  check ((created_by_type = 'user') = (created_by is not null))
);

-- Request toko yang tercakup dalam satu revisi rencana.
create table proposal_requests (
  proposal_id uuid not null,
  revision integer not null,
  request_id uuid not null references requests (id),
  primary key (proposal_id, revision, request_id),
  foreign key (proposal_id, revision)
    references proposal_revisions (proposal_id, revision) on delete cascade
);
create index on proposal_requests (request_id);

-- Status retur diturunkan dari rencana dan penugasan, sama seperti request.
create table returns (
  id uuid primary key default gen_random_uuid(),
  number bigint generated always as identity unique,
  store_id uuid not null references stores (id),
  product_id uuid not null references products (id),
  assignment_id uuid,
  qty integer not null check (qty > 0),
  reason text not null check (reason in ('damaged_packaging', 'unsold', 'expired', 'other')),
  reason_note text check (char_length(reason_note) <= 500),
  created_by uuid not null references users (id),
  idempotency_key uuid not null,
  created_at timestamptz not null default now(),
  unique (created_by, idempotency_key),
  check (reason <> 'other' or reason_note is not null)
);
create index on returns (store_id, created_at desc);

-- delivery: gudang ke toko; transfer: toko ke toko; return_pickup: toko ke gudang.
create table proposal_tasks (
  id uuid primary key default gen_random_uuid(),
  proposal_id uuid not null,
  revision integer not null,
  position smallint not null,
  type text not null check (type in ('delivery', 'transfer', 'return_pickup')),
  sales_id uuid not null references users (id),
  source_store_id uuid references stores (id),
  destination_store_id uuid references stores (id),
  return_id uuid references returns (id),
  scheduled_start timestamptz not null,
  scheduled_end timestamptz not null,
  reason text,
  unique (proposal_id, revision, position),
  foreign key (proposal_id, revision)
    references proposal_revisions (proposal_id, revision) on delete cascade,
  check (scheduled_end > scheduled_start),
  constraint proposal_tasks_direction_check check (
    (type = 'delivery' and source_store_id is null and destination_store_id is not null)
    or (type = 'transfer' and source_store_id <> destination_store_id
        and source_store_id is not null and destination_store_id is not null)
    or (type = 'return_pickup' and source_store_id is not null and destination_store_id is null)
  ),
  check ((type = 'return_pickup') = (return_id is not null))
);
create index on proposal_tasks (return_id);

create table proposal_task_items (
  task_id uuid not null references proposal_tasks (id) on delete cascade,
  product_id uuid not null references products (id),
  desired_qty integer not null check (desired_qty >= 0),
  qty integer not null check (qty > 0),
  evidence jsonb not null default '{}',
  primary key (task_id, product_id)
);

create table assignments (
  id uuid primary key default gen_random_uuid(),
  number bigint generated always as identity unique,
  -- unique: satu tugas rencana menghasilkan paling banyak satu penugasan.
  proposal_task_id uuid not null unique references proposal_tasks (id),
  type text not null check (type in ('delivery', 'transfer', 'return_pickup')),
  sales_id uuid not null references users (id),
  source_store_id uuid references stores (id),
  destination_store_id uuid references stores (id),
  return_id uuid references returns (id),
  scheduled_start timestamptz not null,
  scheduled_end timestamptz not null,
  status text not null default 'assigned'
    check (status in ('assigned', 'shipped', 'arrived', 'received',
                      'received_with_discrepancy', 'picked_up', 'failed')),
  shipped_at timestamptz,
  arrived_at timestamptz,
  completed_at timestamptz,
  sales_note text,
  receiver_note text,
  received_by uuid references users (id),
  failed_at timestamptz,
  failure_reason text,
  discrepancy_reviewed_by uuid references users (id),
  discrepancy_reviewed_at timestamptz,
  discrepancy_note text,
  created_at timestamptz not null default now(),
  constraint assignments_direction_check check (
    (type = 'delivery' and source_store_id is null and destination_store_id is not null)
    or (type = 'transfer' and source_store_id <> destination_store_id
        and source_store_id is not null and destination_store_id is not null)
    or (type = 'return_pickup' and source_store_id is not null and destination_store_id is null)
  ),
  check ((type = 'return_pickup') = (return_id is not null)),
  check (case when type = 'return_pickup' then status in ('assigned', 'picked_up', 'failed')
         else status <> 'picked_up' end)
);
create index on assignments (sales_id, scheduled_start);
create index on assignments (destination_store_id, created_at desc);
create index on assignments (source_store_id, created_at desc);
create index on assignments (scheduled_start);
-- Satu retur hanya boleh punya satu penjemputan yang tidak gagal.
create unique index assignments_one_active_per_return on assignments (return_id)
  where status <> 'failed';

alter table returns
  add foreign key (assignment_id) references assignments (id);

create table assignment_items (
  id uuid primary key default gen_random_uuid(),
  assignment_id uuid not null references assignments (id) on delete cascade,
  product_id uuid not null references products (id),
  planned_qty integer not null check (planned_qty > 0),
  shipped_qty integer,
  -- Dicatat sales: jumlah yang diserahkan ke toko atau retur yang diambil.
  handled_qty integer check (handled_qty between 0 and planned_qty),
  received_qty integer,
  unique (assignment_id, product_id),
  -- Sales tidak boleh mengubah jumlah yang sudah disetujui.
  check (shipped_qty is null or shipped_qty = planned_qty),
  check (received_qty is null
     or (shipped_qty is not null and received_qty between 0 and shipped_qty))
);
create index on assignment_items (product_id);

create table request_allocations (
  request_item_id uuid not null references request_items (id),
  assignment_item_id uuid not null references assignment_items (id),
  allocated_qty integer not null check (allocated_qty > 0),
  primary key (request_item_id, assignment_item_id)
);
create index on request_allocations (assignment_item_id);

alter table stock_movements
  add foreign key (assignment_id) references assignments (id),
  add column sales_id uuid references users (id),
  add column returned_delta integer not null default 0,
  drop constraint stock_movements_location_check,
  drop constraint stock_movements_event_type_check,
  drop constraint stock_movements_check,
  drop constraint stock_movements_check1,
  add constraint stock_movements_location_check check (
    (location = 'warehouse' and store_id is null and sales_id is null)
    or (location = 'store' and store_id is not null and sales_id is null)
    or (location = 'sales' and sales_id is not null and store_id is null)
  ),
  add constraint stock_movements_warehouse_only_check
    check (location = 'warehouse' or (reserved_delta = 0 and returned_delta = 0)),
  add constraint stock_movements_event_type_check check (event_type in (
    'initial', 'reserve', 'release', 'ship', 'receive', 'return_pickup', 'report_validated'));
create index on stock_movements (sales_id, product_id, created_at desc);

-- Teks siap tampil untuk layar Riwayat Aktivitas dan Audit Log.
alter table audit_logs
  add column code text,
  add column title text not null default '',
  add column description text not null default '',
  add column sales_id uuid references users (id);
create index on audit_logs (actor_id, id desc);
create index on audit_logs (sales_id, id desc);
"""


def upgrade() -> None:
    op.execute(GUARD)
    op.execute(SCHEMA)
    for table in NEW_TABLES:
        op.execute(f"alter table public.{table} enable row level security")
    op.execute("revoke all on all tables in schema public from anon, authenticated")
    op.execute("revoke all on all sequences in schema public from anon, authenticated")


def downgrade() -> None:
    raise NotImplementedError("Migrasi satu arah: buat ulang database lokal bila perlu mundur.")
