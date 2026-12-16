from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Subscription, TokenUsageLog, User

PLAN_CATALOG: List[Dict[str, Any]] = [
    {
        "plan_code": "free",
        "name": "Starter Free",
        "price_monthly_usd": 0.0,
        "daily_token_quota": settings.free_plan_daily_tokens,
        "features": [
            "PDF, DOCX, XLSX, CSV & TXT analysis",
            "Standard AI Chat & RAG citations",
            "Up to 50,000 daily tokens",
        ],
    },
    {
        "plan_code": "pro",
        "name": "Knowly Pro",
        "price_monthly_usd": 19.0,
        "daily_token_quota": settings.pro_plan_daily_tokens,
        "features": [
            "Multi-model switching (GPT-4o, Gemini Pro, Ollama)",
            "Autonomous Research & Coding Agents",
            "Multimodal Vision, Audio & Video studio",
            "Up to 1,000,000 daily tokens",
        ],
    },
    {
        "plan_code": "enterprise",
        "name": "Enterprise Workspace",
        "price_monthly_usd": 79.0,
        "daily_token_quota": 5000000,
        "features": [
            "Dedicated PostgreSQL + pgvector & Redis cluster",
            "Admin monitoring, backups & RBAC controls",
            "Priority multi-provider failover",
            "5,000,000 daily tokens",
        ],
    },
]

PLAN_BY_CODE = {p["plan_code"]: p for p in PLAN_CATALOG}


def get_or_create_subscription(db: Session, user: User) -> Subscription:
    sub = db.query(Subscription).filter(Subscription.user_id == user.id).first()
    if sub:
        return sub
    plan = PLAN_BY_CODE.get(user.plan_tier, PLAN_BY_CODE["free"])
    sub = Subscription(
        user_id=user.id,
        plan_code=plan["plan_code"],
        status="active",
        monthly_token_quota=plan["daily_token_quota"],
        tokens_used_today=0,
        updated_at=datetime.now(timezone.utc),
    )
    db.add(sub)
    db.flush()
    return sub


def record_token_usage(
    db: Session,
    user: User,
    endpoint: str,
    provider: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    latency_ms: int = 0,
    usage_status: str = "success",
) -> None:
    total = max(0, prompt_tokens + completion_tokens)
    log = TokenUsageLog(
        user_id=user.id,
        endpoint=endpoint,
        provider=provider,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total,
        latency_ms=latency_ms,
        status=usage_status,
        created_at=datetime.now(timezone.utc),
    )
    db.add(log)
    sub = get_or_create_subscription(db, user)
    sub.tokens_used_today = (sub.tokens_used_today or 0) + total
    sub.updated_at = datetime.now(timezone.utc)
    db.add(sub)


def enforce_token_quota(db: Session, user: User) -> Subscription:
    sub = get_or_create_subscription(db, user)
    if sub.tokens_used_today >= sub.monthly_token_quota:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Plan token limit reached. Upgrade to Knowly Pro or Enterprise for higher quotas.",
        )
    return sub
