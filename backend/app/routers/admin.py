import platform
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import check_db_connection, engine, get_db
from app.models import (
    AgentTask,
    Conversation,
    Document,
    ResearchReport,
    SystemErrorLog,
    TokenUsageLog,
    User,
)
from app.schemas import AdminUserUpdateRequest
from app.services.backup_service import create_database_backup, list_backups
from app.services.billing_service import get_or_create_subscription
from app.services.cache_service import cache_service
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/admin", tags=["Admin & System Monitoring"])


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_admin and current_user.email.lower() not in settings.admin_email_list:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges are required.",
        )
    return current_user


@router.get("/overview", summary="Admin platform analytics overview")
def admin_overview(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    total_tokens = db.query(func.coalesce(func.sum(TokenUsageLog.total_tokens), 0)).scalar() or 0
    avg_latency = db.query(func.coalesce(func.avg(TokenUsageLog.latency_ms), 0)).scalar() or 0
    return {
        "total_users": db.query(User).count(),
        "active_users": db.query(User).filter(User.is_active.is_(True)).count(),
        "total_documents": db.query(Document).count(),
        "total_conversations": db.query(Conversation).count(),
        "total_research_reports": db.query(ResearchReport).count(),
        "total_agent_tasks": db.query(AgentTask).count(),
        "total_tokens_logged": int(total_tokens),
        "avg_latency_ms": round(float(avg_latency), 1),
        "error_count": db.query(SystemErrorLog).count(),
        "cache_backend": cache_service.backend_name(),
        "database_backend": engine.dialect.name,
    }


@router.get("/users", summary="List all registered users and plans")
def admin_list_users(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(desc(User.created_at)).all()
    return {
        "total": len(users),
        "users": [
            {
                "id": u.id,
                "full_name": u.full_name,
                "email": u.email,
                "role": u.role,
                "is_admin": u.is_admin,
                "plan_tier": u.plan_tier,
                "is_active": u.is_active,
                "created_at": u.created_at,
            }
            for u in users
        ],
    }


@router.patch("/users/{user_id}", summary="Manage a user's active state, admin role, or plan tier")
def admin_update_user(
    user_id: str,
    payload: AdminUserUpdateRequest,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.is_admin is not None:
        user.is_admin = payload.is_admin
    if payload.plan_tier is not None:
        user.plan_tier = payload.plan_tier
        sub = get_or_create_subscription(db, user)
        sub.plan_code = payload.plan_tier
        sub.monthly_token_quota = (
            5000000
            if payload.plan_tier == "enterprise"
            else (settings.pro_plan_daily_tokens if payload.plan_tier == "pro" else settings.free_plan_daily_tokens)
        )
        db.add(sub)
    user.updated_at = datetime.now(timezone.utc)
    db.add(user)
    db.commit()
    db.refresh(user)
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "is_active": user.is_active,
        "is_admin": user.is_admin,
        "plan_tier": user.plan_tier,
    }


@router.get("/usage", summary="Inspect token and endpoint usage logs")
def admin_usage_logs(
    limit: int = Query(default=40, ge=1, le=200),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows = db.query(TokenUsageLog).order_by(desc(TokenUsageLog.created_at)).limit(limit).all()
    return {
        "total": len(rows),
        "logs": [
            {
                "id": r.id,
                "user_id": r.user_id,
                "endpoint": r.endpoint,
                "provider": r.provider,
                "model": r.model,
                "total_tokens": r.total_tokens,
                "latency_ms": r.latency_ms,
                "status": r.status,
                "created_at": r.created_at,
            }
            for r in rows
        ],
    }


@router.get("/errors", summary="Inspect recent system error logs")
def admin_error_logs(
    limit: int = Query(default=40, ge=1, le=200),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows = db.query(SystemErrorLog).order_by(desc(SystemErrorLog.created_at)).limit(limit).all()
    return {
        "total": len(rows),
        "errors": [
            {
                "id": e.id,
                "endpoint": e.endpoint,
                "method": e.method,
                "status_code": e.status_code,
                "error_type": e.error_type,
                "message": e.message,
                "created_at": e.created_at,
            }
            for e in rows
        ],
    }


@router.get("/monitoring", summary="System health, database, Redis/cache, and backup status")
def admin_system_monitoring(_admin: User = Depends(require_admin)):
    db_ok, db_err = check_db_connection()
    return {
        "status": "healthy" if db_ok else "degraded",
        "database_connected": db_ok,
        "database_error": db_err,
        "database_backend": engine.dialect.name,
        "cache_backend": cache_service.backend_name(),
        "environment": settings.app_env,
        "python_version": platform.python_version(),
        "backups": list_backups(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.post("/backup", summary="Trigger an immediate automated database backup")
def admin_trigger_backup(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    backup_meta = create_database_backup(db)
    return {"backup_created": True, **backup_meta}
