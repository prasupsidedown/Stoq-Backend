from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload

from app.core.db import Db
from app.core.schemas import READ
from app.core.security import SalesOrSupervisor
from app.models import AuditLog
from app.modules.activities.schemas import ActivityOut, EntityType

router = APIRouter(prefix="/activities", tags=["Riwayat & audit log"])


@router.get(
    "",
    summary="Riwayat aktivitas, terbaru lebih dulu (Sales 08, Supervisor 08)",
    description="Sales hanya melihat aktivitasnya sendiri; supervisor melihat semuanya.",
    **READ,
)
def list_activities(
    user: SalesOrSupervisor,
    db: Db,
    entity_type: EntityType | None = None,
    before: Annotated[int | None, Query(ge=1, le=2**63 - 1)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[ActivityOut]:
    query = select(AuditLog).where(AuditLog.organization_id == user.organization_id)
    if user.role == "sales":
        query = query.where(or_(AuditLog.actor_id == user.id, AuditLog.sales_id == user.id))
    if entity_type:
        query = query.where(AuditLog.entity_type == entity_type)
    if before:
        query = query.where(AuditLog.id < before)
    rows = db.scalars(
        query.options(joinedload(AuditLog.actor)).order_by(AuditLog.id.desc()).limit(limit)
    )
    return [ActivityOut.model_validate(row) for row in rows]
