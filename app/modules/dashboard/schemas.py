from app.core.schemas import Output
from app.modules.stores.schemas import ProductRef, StoreInventoryOut


class WarehouseItemOut(Output):
    product: ProductRef
    on_hand: int
    reserved: int
    available: int


class DashboardOut(Output):
    active_stores: int
    low_stock_items: int
    open_requests: int
    active_assignments: int
    pending_proposals: int
    pending_reports: int
    unreviewed_discrepancies: int
    warehouse: list[WarehouseItemOut]
    stores: list[StoreInventoryOut]
