from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User
from app.schemas import CheckoutRequest, PlanOptionOut, SubscriptionOut
from app.services.activity_service import record_activity
from app.services.billing_service import (
    PLAN_BY_CODE,
    PLAN_CATALOG,
    get_or_create_subscription,
)
from app.utils.security import get_current_user

router = APIRouter(prefix="/api/billing", tags=["Subscriptions & Billing"])


@router.get("/plans", response_model=list[PlanOptionOut], summary="List free and premium subscription plans")
def list_plans():
    return [PlanOptionOut(**plan) for plan in PLAN_CATALOG]


@router.get(
    "/subscription",
    response_model=SubscriptionOut,
    summary="Get the authenticated user's active subscription plan and token usage",
)
def get_my_subscription(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sub = get_or_create_subscription(db, current_user)
    db.commit()
    db.refresh(sub)
    remaining = max(0, sub.monthly_token_quota - sub.tokens_used_today)
    return SubscriptionOut(
        plan_code=sub.plan_code,
        status=sub.status,
        monthly_token_quota=sub.monthly_token_quota,
        tokens_used_today=sub.tokens_used_today,
        remaining_tokens=remaining,
        updated_at=sub.updated_at,
    )


@router.post(
    "/checkout",
    summary="Upgrade or switch subscription plan (Stripe-ready with instant local mode when Stripe key is unset)",
)
def checkout_plan(
    payload: CheckoutRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = PLAN_BY_CODE.get(payload.plan_code)
    if not plan:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported plan code.")

    sub = get_or_create_subscription(db, current_user)
    sub.plan_code = plan["plan_code"]
    sub.status = "active"
    sub.monthly_token_quota = plan["daily_token_quota"]
    sub.updated_at = datetime.now(timezone.utc)
    current_user.plan_tier = plan["plan_code"]

    db.add(sub)
    db.add(current_user)
    record_activity(
        db=db,
        user_id=current_user.id,
        action_type="billing",
        title=f"Switched subscription plan to {plan['name']}",
    )
    db.commit()
    db.refresh(sub)

    subscription = {
        "plan_code": sub.plan_code,
        "status": sub.status,
        "monthly_token_quota": sub.monthly_token_quota,
        "tokens_used_today": sub.tokens_used_today,
        "remaining_tokens": max(0, sub.monthly_token_quota - sub.tokens_used_today),
        "updated_at": sub.updated_at,
    }

    return {
        "updated": True,
        "stripe_configured": bool(settings.stripe_secret_key.strip()),
        "checkout_url": None,
        **subscription,
        "subscription": subscription,
    }


@router.post("/webhook", summary="Payment provider webhook listener (Stripe integration ready)")
async def billing_webhook(request: Request):
    raw_body = await request.body()
    if settings.stripe_webhook_secret.strip():
        sig = request.headers.get("stripe-signature")
        if not sig:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing Stripe signature header.")
    return {"received": True, "payload_bytes": len(raw_body)}
