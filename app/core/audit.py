from sqlalchemy.orm import Session

from app.models import AuditLog, StockReport, StockRequest, StockReturn, StoreVisit, User

Entity = StockRequest | StockReport | StockReturn | StoreVisit

ENTITY_TYPES = {
    StockRequest: "request",
    StockReport: "stock_report",
    StockReturn: "return",
    StoreVisit: "visit",
}


def log_event(
    db: Session, user: User, entity: Entity, event_type: str, *, title: str, description: str
) -> None:
    """Catat kejadian; ditampilkan di Riwayat Aktivitas sales dan Audit Log supervisor."""
    db.add(
        AuditLog(
            organization_id=user.organization_id,
            entity_type=ENTITY_TYPES[type(entity)],
            entity_id=entity.id,
            event_type=event_type,
            code=getattr(entity, "code", None),
            title=title,
            description=description,
            actor_type="user",
            actor_id=user.id,
        )
    )
