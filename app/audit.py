from sqlalchemy.orm import Session
from app.models import AuditEvent

def record_audit(db: Session, user_id: int | None, event_type: str, detail: str = ""):
    db.add(AuditEvent(user_id=user_id, event_type=event_type, detail=detail[:4000]))
    db.commit()
