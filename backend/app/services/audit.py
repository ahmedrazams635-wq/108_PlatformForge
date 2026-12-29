from sqlalchemy.orm import Session

from app.models import AuditEvent


def record(db: Session, actor: str, action: str, target: str, team_id=None, **details) -> None:
    """Added to the caller's transaction, so an action and its audit row commit together."""
    db.add(AuditEvent(actor=actor, action=action, target=target, team_id=team_id, details=details))
