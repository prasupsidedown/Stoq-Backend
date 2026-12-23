import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.core.schemas import Output
from app.modules.assignments.schemas import AssignmentStatus, SalesRef, TaskType
from app.modules.auth.schemas import StoreRef
from app.modules.sales.schemas import TaskProgress
from app.modules.stores.schemas import ProductRef, StockStatus


class DashboardOut(Output):
    area: str
    pending_proposals: int
    pending_reports: int
    total_units: int = Field(description="Gudang + stok bawaan sales + toko.")
    open_requests: int
    tasks_today: TaskProgress
    scheduled_return_units: int
    low_stock_items: int
    unreviewed_discrepancies: int


class WarehouseItemOut(Output):
    product: ProductRef
    on_hand: int
    reserved: int
    available: int
    returned: int = Field(description="Barang retur; tidak dihitung sebagai stok layak kirim.")


class WarehouseStockOut(Output):
    name: str
    total_units: int
    items: list[WarehouseItemOut]


class SalesStockOut(Output):
    sales: SalesRef
    total_units: int


class StoreStockOut(Output):
    store: StoreRef
    total_units: int
    low_stock_count: int


class AttentionOut(Output):
    store: StoreRef
    product: ProductRef
    recorded_qty: int
    reorder_point: int
    stock_status: StockStatus
    proposal_id: uuid.UUID | None = Field(description="Rencana aktif yang mengisi stok ini.")


class StockMonitoringOut(Output):
    total_units: int
    updated_at: datetime
    warehouse: WarehouseStockOut
    sales: list[SalesStockOut]
    stores: list[StoreStockOut]
    needs_attention: list[AttentionOut]


class FieldActivityOut(Output):
    sales: SalesRef
    type: TaskType | Literal["visit"]
    store: StoreRef
    status: AssignmentStatus | None = Field(description="null untuk kunjungan yang sudah tercatat.")
    scheduled_start: datetime | None
    scheduled_end: datetime | None
    assignment_id: uuid.UUID | None


class SalesMonitoringOut(Output):
    tasks_today: TaskProgress
    recent: list[FieldActivityOut]
