from fastapi import Request
from sqlalchemy.orm import Session

from ..models import AuditLog
from .ratelimit import client_ip


def record(
    db: Session,
    *,
    actor_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int | str | None = None,
    details: dict | None = None,
    request: Request | None = None,
) -> None:
    """Add an audit entry to the current transaction (caller commits)."""
    db.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else None,
            details=details or {},
            ip_address=client_ip(request) if request else None,
        )
    )
