import uuid

from sqlalchemy.orm import Session

from app.models import (
    Assignment,
    AuditLog,
    Proposal,
    StockReport,
    StockRequest,
    StockReturn,
    StoreVisit,
    User,
)

Entity = StockRequest | StockReport | StockReturn | StoreVisit | Proposal | Assignment

ENTITY_TYPES = {
    StockRequest: "request",
    StockReport: "stock_report",
    StockReturn: "return",
    StoreVisit: "visit",
    Proposal: "proposal",
    Assignment: "assignment",
}


def log_event(
    db: Session,
    user: User | None,
    entity: Entity,
    event_type: str,
    *,
    title: str,
    description: str,
    organization_id: uuid.UUID | None = None,
    actor_type: str = "user",
    sales_id: uuid.UUID | None = None,
) -> None:
    """Catat kejadian; ditampilkan di Riwayat Aktivitas sales dan Audit Log supervisor.

    Tanpa user (pelakunya agent atau sistem), organization_id dan actor_type wajib diisi.
    """
    db.add(
        AuditLog(
            organization_id=user.organization_id if user else organization_id,
            entity_type=ENTITY_TYPES[type(entity)],
            entity_id=entity.id,
            event_type=event_type,
            code=getattr(entity, "code", None),
            title=title,
            description=description,
            actor_type=actor_type,
            actor_id=user.id if user else None,
            sales_id=sales_id,
        )
    )
