"""Skema awal STOQ + RLS."""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TABLES = [
    "organizations",
    "users",
    "stores",
    "sales_store_assignments",
    "products",
    "store_inventory",
    "warehouse_inventory",
    "requests",
    "request_items",
    "stock_reports",
    "stock_report_items",
    "agent_runs",
    "tool_logs",
    "proposals",
    "proposal_revisions",
    "proposal_items",
    "assignments",
    "assignment_items",
    "request_allocations",
    "stock_movements",
    "audit_logs",
]

SCHEMA = """
create table organizations (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  created_at timestamptz not null default now()
);

-- Role dan organisasi hanya bersumber dari tabel ini, bukan dari klaim JWT.
create table users (
  id uuid primary key references auth.users (id) on delete restrict,
  organization_id uuid not null references organizations (id),
  name text not null,
  email text not null unique,
  role text not null check (role in ('store', 'sales', 'supervisor')),
  active boolean not null default true,
  created_at timestamptz not null default now()
);
create index on users (organization_id);

create table stores (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references organizations (id),
  name text not null,
  address text not null,
  store_user_id uuid unique references users (id),
  active boolean not null default true,
  created_at timestamptz not null default now()
);
create index on stores (organization_id);

create table sales_store_assignments (
  sales_id uuid not null references users (id),
  store_id uuid not null references stores (id),
  primary key (sales_id, store_id)
);
create index on sales_store_assignments (store_id);

create table products (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references organizations (id),
  sku text not null,
  name text not null,
  unit text not null,
  created_at timestamptz not null default now(),
  unique (organization_id, sku)
);

-- version naik setiap kali recorded_qty berubah; dipakai untuk mendeteksi laporan usang.
create table store_inventory (
  store_id uuid not null references stores (id),
  product_id uuid not null references products (id),
  recorded_qty integer not null check (recorded_qty >= 0),
  reorder_point integer not null check (reorder_point >= 0),
  target_stock integer not null,
  version integer not null default 1,
  updated_at timestamptz not null default now(),
  primary key (store_id, product_id),
  check (target_stock >= reorder_point)
);
create index on store_inventory (product_id);

create table warehouse_inventory (
  product_id uuid primary key references products (id),
  on_hand integer not null check (on_hand >= 0),
  reserved integer not null default 0 check (reserved >= 0),
  version integer not null default 1,
  updated_at timestamptz not null default now(),
  check (reserved <= on_hand)
);

-- Status request (submitted/planned/approved/shipped/received) diturunkan dari alokasi.
-- Hanya penolakan eksplisit supervisor yang disimpan.
create table requests (
  id uuid primary key default gen_random_uuid(),
  store_id uuid not null references stores (id),
  created_by uuid not null references users (id),
  note text check (char_length(note) <= 500),
  idempotency_key uuid not null,
  rejected_by uuid references users (id),
  rejected_at timestamptz,
  rejection_reason text,
  created_at timestamptz not null default now(),
  unique (created_by, idempotency_key),
  check ((rejected_by is null) = (rejected_at is null))
);
create index on requests (store_id, created_at desc);

create table request_items (
  id uuid primary key default gen_random_uuid(),
  request_id uuid not null references requests (id) on delete cascade,
  product_id uuid not null references products (id),
  requested_qty integer not null check (requested_qty > 0),
  unique (request_id, product_id)
);
create index on request_items (product_id);

create table stock_reports (
  id uuid primary key default gen_random_uuid(),
  store_id uuid not null references stores (id),
  reporter_id uuid not null references users (id),
  source text not null check (source in ('store', 'sales')),
  status text not null default 'pending'
    check (status in ('pending', 'validated', 'rejected', 'stale')),
  note text check (char_length(note) <= 500),
  idempotency_key uuid not null,
  observed_at timestamptz not null default now(),
  reviewed_by uuid references users (id),
  reviewed_at timestamptz,
  review_note text,
  unique (reporter_id, idempotency_key)
);
create index on stock_reports (store_id, observed_at desc);
create index on stock_reports (observed_at) where status = 'pending';

create table stock_report_items (
  report_id uuid not null references stock_reports (id) on delete cascade,
  product_id uuid not null references products (id),
  actual_qty integer not null check (actual_qty >= 0),
  recorded_qty integer not null check (recorded_qty >= 0),
  base_inventory_version integer not null,
  primary key (report_id, product_id)
);
create index on stock_report_items (product_id);

create table agent_runs (
  id uuid primary key default gen_random_uuid(),
  organization_id uuid not null references organizations (id),
  store_id uuid references stores (id),
  trigger text not null
    check (trigger in ('request', 'stock_report', 'manual', 'revision', 'delivery_failed')),
  triggered_by uuid references users (id),
  status text not null default 'queued'
    check (status in ('queued', 'running', 'succeeded', 'failed')),
  attempts integer not null default 0,
  summary text,
  error_code text,
  error_message text,
  created_at timestamptz not null default now(),
  started_at timestamptz,
  finished_at timestamptz
);
create index on agent_runs (organization_id, created_at desc);
create index on agent_runs (created_at) where status in ('queued', 'running');

-- Ringkasan pemanggilan tool saja, bukan chain-of-thought model.
create table tool_logs (
  id bigint generated always as identity primary key,
  run_id uuid not null references agent_runs (id) on delete cascade,
  tool_name text not null,
  status text not null check (status in ('succeeded', 'failed')),
  input_summary jsonb not null default '{}',
  result_summary jsonb not null default '{}',
  error_code text,
  started_at timestamptz not null default now(),
  finished_at timestamptz
);
create index on tool_logs (run_id);

create table proposals (
  id uuid primary key default gen_random_uuid(),
  store_id uuid not null references stores (id),
  run_id uuid references agent_runs (id),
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
create index on proposals (store_id, created_at desc);
-- Satu rencana aktif per toko supaya job berdekatan tidak membuat proposal ganda.
create unique index proposals_one_active_per_store on proposals (store_id)
  where status in ('pending_approval', 'approved', 'needs_revision');

create table proposal_revisions (
  proposal_id uuid not null references proposals (id) on delete cascade,
  revision integer not null check (revision >= 1),
  sales_id uuid references users (id),
  created_by uuid references users (id),
  created_by_type text not null check (created_by_type in ('agent', 'user')),
  reason text,
  snapshot jsonb not null default '{}',
  created_at timestamptz not null default now(),
  primary key (proposal_id, revision),
  check ((created_by_type = 'user') = (created_by is not null))
);

create table proposal_items (
  proposal_id uuid not null,
  revision integer not null,
  product_id uuid not null references products (id),
  desired_qty integer not null check (desired_qty >= 0),
  qty integer not null check (qty > 0),
  evidence jsonb not null default '{}',
  primary key (proposal_id, revision, product_id),
  foreign key (proposal_id, revision)
    references proposal_revisions (proposal_id, revision) on delete cascade
);
create index on proposal_items (product_id);

create table assignments (
  id uuid primary key default gen_random_uuid(),
  -- unique: satu proposal menghasilkan paling banyak satu penugasan.
  proposal_id uuid not null unique,
  proposal_revision integer not null,
  store_id uuid not null references stores (id),
  sales_id uuid not null references users (id),
  status text not null default 'assigned'
    check (status in ('assigned', 'shipped', 'received', 'received_with_discrepancy', 'failed')),
  note text,
  shipped_at timestamptz,
  received_at timestamptz,
  received_by uuid references users (id),
  failed_at timestamptz,
  failure_reason text,
  discrepancy_reviewed_by uuid references users (id),
  discrepancy_reviewed_at timestamptz,
  discrepancy_note text,
  created_at timestamptz not null default now(),
  foreign key (proposal_id, proposal_revision)
    references proposal_revisions (proposal_id, revision)
);
create index on assignments (sales_id, status);
create index on assignments (store_id, created_at desc);

create table assignment_items (
  id uuid primary key default gen_random_uuid(),
  assignment_id uuid not null references assignments (id) on delete cascade,
  product_id uuid not null references products (id),
  planned_qty integer not null check (planned_qty > 0),
  shipped_qty integer,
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

-- Ledger: satu baris per mutasi. idempotency_key unik mencegah mutasi ganda.
create table stock_movements (
  id bigint generated always as identity primary key,
  location text not null check (location in ('warehouse', 'store')),
  store_id uuid references stores (id),
  product_id uuid not null references products (id),
  event_type text not null
    check (event_type in ('initial', 'reserve', 'release', 'ship', 'receive', 'report_validated')),
  on_hand_delta integer not null default 0,
  reserved_delta integer not null default 0,
  assignment_id uuid references assignments (id),
  report_id uuid references stock_reports (id),
  actor_type text not null check (actor_type in ('user', 'agent', 'system')),
  actor_id uuid references users (id),
  idempotency_key text not null unique,
  created_at timestamptz not null default now(),
  check ((location = 'store') = (store_id is not null)),
  check (location = 'warehouse' or reserved_delta = 0)
);
create index on stock_movements (store_id, product_id, created_at desc);
create index on stock_movements (product_id, created_at desc);

create table audit_logs (
  id bigint generated always as identity primary key,
  organization_id uuid not null references organizations (id),
  entity_type text not null,
  entity_id uuid not null,
  event_type text not null,
  actor_type text not null check (actor_type in ('user', 'agent', 'system')),
  actor_id uuid references users (id),
  details jsonb not null default '{}',
  created_at timestamptz not null default now()
);
create index on audit_logs (entity_type, entity_id, created_at);
create index on audit_logs (organization_id, created_at desc);
"""

# Aplikasi mobile tidak pernah mengakses tabel langsung; semua lewat backend yang terhubung
# sebagai pemilik tabel. RLS aktif tanpa policy = anon/authenticated ditolak total.
LOCKDOWN = """
revoke all on all tables in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;
alter default privileges in schema public revoke all on tables from anon, authenticated;
alter default privileges in schema public revoke all on sequences from anon, authenticated;
"""


def upgrade() -> None:
    op.execute(SCHEMA)
    for table in [*TABLES, "alembic_version"]:
        op.execute(f"alter table public.{table} enable row level security")
    op.execute(LOCKDOWN)


def downgrade() -> None:
    op.execute("drop table " + ", ".join(f"public.{t}" for t in TABLES) + " cascade")
