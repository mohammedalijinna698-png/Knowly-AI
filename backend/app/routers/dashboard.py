from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import ActivityLog, Conversation, Document, Message, Summary, User
from app.schemas import (
    ActivityListResponse,
    ActivityLogOut,
    DashboardOverviewResponse,
    DocumentOut,
)
from app.utils.rate_limit import rate_limit
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])

dashboard_rate_limit = rate_limit("dashboard", lambda: settings.rate_limit_default_per_min)


@router.get(
    "/overview",
    response_model=DashboardOverviewResponse,
    summary="Get real database-driven analytics for the authenticated user",
    dependencies=[Depends(dashboard_rate_limit)],
)
def get_dashboard_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    total_documents = (
        db.query(func.count(Document.id))
        .filter(Document.user_id == current_user.id)
        .scalar()
        or 0
    )

    storage_used_bytes = (
        db.query(func.coalesce(func.sum(Document.size_bytes), 0))
        .filter(Document.user_id == current_user.id)
        .scalar()
        or 0
    )

    questions_asked = (
        db.query(func.count(Message.id))
        .join(Conversation, Message.conversation_id == Conversation.id)
        .filter(
            Conversation.user_id == current_user.id,
            Message.role == "user",
        )
        .scalar()
        or 0
    )

    summaries_generated = (
        db.query(func.count(Summary.id))
        .filter(Summary.user_id == current_user.id)
        .scalar()
        or 0
    )

    recent_docs = (
        db.query(Document)
        .filter(Document.user_id == current_user.id)
        .order_by(desc(Document.uploaded_at))
        .limit(5)
        .all()
    )

    recent_activity = (
        db.query(ActivityLog)
        .filter(ActivityLog.user_id == current_user.id)
        .order_by(desc(ActivityLog.created_at))
        .limit(10)
        .all()
    )

    return DashboardOverviewResponse(
        total_documents=int(total_documents),
        questions_asked=int(questions_asked),
        summaries_generated=int(summaries_generated),
        storage_used_bytes=int(storage_used_bytes),
        recent_documents=[DocumentOut.model_validate(d) for d in recent_docs],
        recent_activity=[ActivityLogOut.model_validate(a) for a in recent_activity],
    )


@router.get(
    "/activity",
    response_model=ActivityListResponse,
    summary="List recent activity logs for the authenticated user",
    dependencies=[Depends(dashboard_rate_limit)],
)
def list_user_activity(
    action_type: Optional[str] = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(ActivityLog).filter(ActivityLog.user_id == current_user.id)
    if action_type and action_type.strip():
        query = query.filter(ActivityLog.action_type == action_type.strip().lower())

    rows = query.order_by(desc(ActivityLog.created_at)).limit(limit).all()
    return ActivityListResponse(
        total=len(rows),
        activities=[ActivityLogOut.model_validate(a) for a in rows],
    )
