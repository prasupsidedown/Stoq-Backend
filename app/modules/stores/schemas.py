import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.core.schemas import Output
from app.modules.auth.schemas import RouteRef

StockStatus = Literal["ok", "low", "empty"]


class ProductRef(Output):
    id: uuid.UUID
    sku: str
    name: str
    unit: str


class StoreOut(Output):
    id: uuid.UUID
    name: str
    address: str
    route: RouteRef | None


class ObservationOut(Output):
    report_id: uuid.UUID
    actual_qty: int
    source: Literal["store", "sales"]
    observed_at: datetime
    is_stale: bool = Field(description="true bila ada mutasi stok setelah observasi ini.")


class InventoryItemOut(Output):
    product: ProductRef
    recorded_qty: int = Field(description="Stok tervalidasi.")
    reorder_point: int
    target_stock: int
    stock_status: StockStatus = Field(description="low: recorded_qty <= reorder_point.")
    updated_at: datetime
    latest_observation: ObservationOut | None = Field(
        description="Laporan stok terakhir yang belum divalidasi. Tampilkan sebagai provisional."
    )


class StoreInventoryOut(Output):
    store: StoreOut
    total_products: int
    total_units: int = Field(description="Jumlah recorded_qty semua produk.")
    low_stock_count: int
    items: list[InventoryItemOut]


class EligibleSalesOut(Output):
    id: uuid.UUID
    name: str
    active_assignments: int
