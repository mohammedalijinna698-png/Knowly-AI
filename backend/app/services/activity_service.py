from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models import ActivityLog


def record_activity(
    db: Session,
    user_id: str,
    action_type: str,
    title: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> ActivityLog:
    """Create an ActivityLog entry in the current database session."""
    entry = ActivityLog(
        user_id=user_id,
        action_type=action_type,
        title=title[:255],
        metadata_json=metadata,
    )
    db.add(entry)
    return entry
