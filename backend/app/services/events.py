from __future__ import annotations

from typing import Any

from sqlmodel import Session

from app.models import EventLog


def record_event(
    session: Session,
    *,
    level: str,
    event_type: str,
    message: str,
    data: dict[str, Any] | None = None,
) -> EventLog:
    event = EventLog(
        level=level, event_type=event_type, message=message, data=data or {}
    )
    session.add(event)
    session.commit()
    session.refresh(event)
    return event
