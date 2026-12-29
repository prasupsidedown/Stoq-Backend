"""Model ORM. Sumber kebenaran skema adalah folder migrations/, bukan file ini."""

import uuid
from datetime import date, datetime

from sqlalchemy import DateTime, FetchedValue, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    name: Mapped[str]
    area: Mapped[str] = mapped_column(server_default=FetchedValue())
    warehouse_name: Mapped[str] = mapped_column(server_default=FetchedValue())


class Route(Base):
    __tablename__ = "routes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str]


class Store(Base):
    __tablename__ = "stores"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str]
    address: Mapped[str]
    store_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    route_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("routes.id"))
    active: Mapped[bool]

    route: Mapped[Route | None] = relationship(lazy="joined")


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str]
    email: Mapped[str]
    role: Mapped[str]
    route_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("routes.id"))
    active: Mapped[bool]

    organization: Mapped[Organization] = relationship(lazy="joined")
    route: Mapped[Route | None] = relationship()
    store: Mapped[Store | None] = relationship(foreign_keys=Store.store_user_id)


class SalesStore(Base):
    __tablename__ = "sales_store_assignments"

    sales_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id"), primary_key=True)


class Product(Base):
    __tablename__ = "products"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    sku: Mapped[str]
    name: Mapped[str]
    unit: Mapped[str]


class StoreInventory(Base):
    __tablename__ = "store_inventory"

    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id"), primary_key=True)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), primary_key=True)
    recorded_qty: Mapped[int]
    reorder_point: Mapped[int]
    target_stock: Mapped[int]
    version: Mapped[int]
    updated_at: Mapped[datetime]

    product: Mapped[Product] = relationship()


class SalesInventory(Base):
    __tablename__ = "sales_inventory"

    sales_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), primary_key=True)
    recorded_qty: Mapped[int]
    version: Mapped[int]
    updated_at: Mapped[datetime]

    product: Mapped[Product] = relationship()


class WarehouseInventory(Base):
    __tablename__ = "warehouse_inventory"

    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), primary_key=True)
    on_hand: Mapped[int]
    reserved: Mapped[int]
    returned_qty: Mapped[int]
    version: Mapped[int]
    updated_at: Mapped[datetime]

    product: Mapped[Product] = relationship()


class StockRequest(Base):
    __tablename__ = "requests"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    number: Mapped[int] = mapped_column(server_default=FetchedValue())
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id"))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str | None]
    idempotency_key: Mapped[uuid.UUID]
    rejected_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    rejected_at: Mapped[datetime | None]
    rejection_reason: Mapped[str | None]
    created_at: Mapped[datetime]

    store: Mapped[Store] = relationship()
    items: Mapped[list["StockRequestItem"]] = relationship()

    @property
    def code(self) -> str:
        return f"REQ-{self.number:03d}"


class StockRequestItem(Base):
    __tablename__ = "request_items"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=FetchedValue())
    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("requests.id"))
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"))
    requested_qty: Mapped[int]

    product: Mapped[Product] = relationship()


class StockReport(Base):
    __tablename__ = "stock_reports"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    number: Mapped[int] = mapped_column(server_default=FetchedValue())
    # Kosong berarti laporan stok bawaan milik reporter.
    store_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("stores.id"))
    reporter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    source: Mapped[str]
    status: Mapped[str]
    note: Mapped[str | None]
    idempotency_key: Mapped[uuid.UUID]
    observed_at: Mapped[datetime]
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None]
    review_note: Mapped[str | None]

    store: Mapped[Store | None] = relationship()
    reporter: Mapped[User] = relationship(foreign_keys=reporter_id)
    items: Mapped[list["StockReportItem"]] = relationship()
    photos: Mapped[list["StockReportPhoto"]] = relationship(order_by="StockReportPhoto.position")

    @property
    def code(self) -> str:
        return f"LPR-{self.number:03d}"


class StockReportItem(Base):
    __tablename__ = "stock_report_items"

    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_reports.id"), primary_key=True)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), primary_key=True)
    actual_qty: Mapped[int]
    recorded_qty: Mapped[int]
    base_inventory_version: Mapped[int]

    product: Mapped[Product] = relationship()

    @property
    def difference(self) -> int:
        return self.actual_qty - self.recorded_qty


class StockReportPhoto(Base):
    __tablename__ = "stock_report_photos"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=FetchedValue())
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_reports.id"))
    position: Mapped[int]
    content_type: Mapped[str]
    # deferred: isi foto hanya dibaca oleh endpoint unduh, bukan setiap daftar laporan.
    content: Mapped[bytes] = mapped_column(deferred=True)


class StoreVisit(Base):
    __tablename__ = "store_visits"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id"))
    sales_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    visited_at: Mapped[datetime]
    result: Mapped[str]
    note: Mapped[str | None]
    idempotency_key: Mapped[uuid.UUID]
    created_at: Mapped[datetime]

    store: Mapped[Store] = relationship()
    sales: Mapped[User] = relationship()


class StockReturn(Base):
    __tablename__ = "returns"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    number: Mapped[int] = mapped_column(server_default=FetchedValue())
    store_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stores.id"))
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"))
    # Pengiriman asal barang; kunci asing ke assignments hanya ada di migrasi.
    assignment_id: Mapped[uuid.UUID | None]
    qty: Mapped[int]
    reason: Mapped[str]
    reason_note: Mapped[str | None]
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    idempotency_key: Mapped[uuid.UUID]
    created_at: Mapped[datetime]

    store: Mapped[Store] = relationship()
    product: Mapped[Product] = relationship()

    @property
    def code(self) -> str:
        return f"RET-{self.number:03d}"


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    entity_type: Mapped[str]
    entity_id: Mapped[uuid.UUID]
    event_type: Mapped[str]
    code: Mapped[str | None]
    title: Mapped[str]
    description: Mapped[str]
    actor_type: Mapped[str]
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    # Sales yang terkait kejadian ini walau bukan pelakunya, misalnya penerima tugas.
    sales_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    details: Mapped[dict] = mapped_column(JSONB, server_default=FetchedValue())
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())

    actor: Mapped[User | None] = relationship(foreign_keys=actor_id)


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    route_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("routes.id"))
    trigger: Mapped[str]
    triggered_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str]
    attempts: Mapped[int] = mapped_column(server_default=FetchedValue())
    summary: Mapped[str | None]
    findings: Mapped[list] = mapped_column(JSONB, server_default=FetchedValue())
    error_code: Mapped[str | None]
    error_message: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]

    route: Mapped[Route | None] = relationship()
    tools: Mapped[list["ToolLog"]] = relationship(order_by="ToolLog.id")


class ToolLog(Base):
    __tablename__ = "tool_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agent_runs.id"))
    tool_name: Mapped[str]
    status: Mapped[str]
    result_summary: Mapped[dict] = mapped_column(JSONB)
    error_code: Mapped[str | None]
    started_at: Mapped[datetime]
    finished_at: Mapped[datetime | None]


class Proposal(Base):
    __tablename__ = "proposals"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    number: Mapped[int] = mapped_column(server_default=FetchedValue())
    route_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("routes.id"))
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.id"))
    plan_date: Mapped[date]
    revision: Mapped[int] = mapped_column(server_default=FetchedValue())
    status: Mapped[str] = mapped_column(server_default=FetchedValue())
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None]
    approved_revision: Mapped[int | None]
    rejected_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    rejected_at: Mapped[datetime | None]
    decision_note: Mapped[str | None]
    failure_code: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
    updated_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())

    route: Mapped[Route] = relationship()

    @property
    def code(self) -> str:
        return f"AI-{self.number:03d}"


class ProposalRevision(Base):
    __tablename__ = "proposal_revisions"

    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_by_type: Mapped[str]
    reason: Mapped[str | None]


class ProposalTask(Base):
    __tablename__ = "proposal_tasks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    proposal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposals.id"))
    revision: Mapped[int]
    position: Mapped[int]
    type: Mapped[str]
    sales_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    source_store_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("stores.id"))
    destination_store_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("stores.id"))
    return_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("returns.id"))
    scheduled_start: Mapped[datetime]
    scheduled_end: Mapped[datetime]
    reason: Mapped[str | None]

    proposal: Mapped[Proposal] = relationship()
    sales: Mapped[User] = relationship()
    source_store: Mapped[Store | None] = relationship(foreign_keys=source_store_id)
    destination_store: Mapped[Store | None] = relationship(foreign_keys=destination_store_id)
    items: Mapped[list["ProposalTaskItem"]] = relationship()


class ProposalTaskItem(Base):
    __tablename__ = "proposal_task_items"

    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposal_tasks.id"), primary_key=True)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), primary_key=True)
    desired_qty: Mapped[int]
    qty: Mapped[int]
    evidence: Mapped[dict] = mapped_column(JSONB)

    product: Mapped[Product] = relationship()


class Assignment(Base):
    __tablename__ = "assignments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    number: Mapped[int] = mapped_column(server_default=FetchedValue())
    proposal_task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("proposal_tasks.id"))
    type: Mapped[str]
    sales_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    source_store_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("stores.id"))
    destination_store_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("stores.id"))
    return_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("returns.id"))
    scheduled_start: Mapped[datetime]
    scheduled_end: Mapped[datetime]
    status: Mapped[str]
    shipped_at: Mapped[datetime | None]
    arrived_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    sales_note: Mapped[str | None]
    receiver_note: Mapped[str | None]
    received_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    failed_at: Mapped[datetime | None]
    failure_reason: Mapped[str | None]
    discrepancy_reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    discrepancy_reviewed_at: Mapped[datetime | None]
    discrepancy_note: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())

    task: Mapped[ProposalTask] = relationship()
    sales: Mapped[User] = relationship(foreign_keys=sales_id)
    source_store: Mapped[Store | None] = relationship(foreign_keys=source_store_id)
    destination_store: Mapped[Store | None] = relationship(foreign_keys=destination_store_id)
    return_request: Mapped[StockReturn | None] = relationship()
    items: Mapped[list["AssignmentItem"]] = relationship()

    @property
    def code(self) -> str:
        return f"{'RTR' if self.type == 'return_pickup' else 'KIR'}-{self.number:03d}"

    @property
    def store(self) -> Store:
        """Toko yang didatangi: tujuan pengiriman, atau toko asal untuk retur."""
        return self.destination_store or self.source_store


class AssignmentItem(Base):
    __tablename__ = "assignment_items"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=FetchedValue())
    assignment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assignments.id"))
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"))
    planned_qty: Mapped[int]
    shipped_qty: Mapped[int | None]
    handled_qty: Mapped[int | None]
    received_qty: Mapped[int | None]

    product: Mapped[Product] = relationship()
