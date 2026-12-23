from datetime import datetime

from pydantic import Field

from app.core.schemas import Output
from app.modules.assignments.schemas import AssignmentOut
from app.modules.auth.schemas import RouteRef
from app.modules.stores.schemas import ProductRef


class CarriedItemOut(Output):
    product: ProductRef
    recorded_qty: int
    updated_at: datetime


class CarriedStockOut(Output):
    total_units: int
    items: list[CarriedItemOut]


class TaskProgress(Output):
    done: int
    total: int


class SalesDashboardOut(Output):
    route: RouteRef | None
    tasks_today: TaskProgress
    next_assignment: AssignmentOut | None = Field(
        description="Tugas berikutnya yang belum selesai."
    )
    carried_units: int
