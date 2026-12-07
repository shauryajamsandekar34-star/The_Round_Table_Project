from datetime import datetime, timedelta, timezone
import json
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, get_db
from app.billing.plans import PLANS, get_effective_subscription, get_plan_spec
from app.billing.usage import get_or_create_usage
from app.config import get_settings
from app.db.models import BillingEvent, Subscription, User

router = APIRouter(tags=["billing"])


class CheckoutRequest(BaseModel):
    plan_code: str = Field(pattern="^(pro|team)$")


class VerifyPaymentRequest(BaseModel):
    plan_code: str = Field(pattern="^(pro|team)$")
    order_id: str = Field(min_length=3, max_length=128)
    payment_id: str = Field(min_length=3, max_length=128)
    signature: str = Field(min_length=3, max_length=256)


@router.get("/api/billing/plans")
async def list_plans():
    return {
        "currency": "INR",
        "test_mode": get_settings().razorpay_test_mode,
        "plans": [
            {
                "code": p.code,
                "name": p.name,
                "tagline": p.tagline,
                "price_inr_monthly": p.price_inr_monthly,
                "price_usd_monthly": p.price_usd_monthly,
                "max_rooms_per_month": p.max_rooms_per_month,
                "max_participants_per_room": p.max_participants_per_room,
                "max_session_minutes": p.max_session_minutes,
                "max_translated_chars_per_month": p.max_translated_chars_per_month,
                "allow_transcript_export": p.allow_transcript_export,
                "allow_team_controls": p.allow_team_controls,
                "features": p.features,
            }
            for p in PLANS.values()
        ],
    }


@router.get("/api/billing/subscription")
async def get_subscription_summary(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sub, plan = await get_effective_subscription(db, user.id)
    usage = await get_or_create_usage(db, user.id)

    events_result = await db.execute(
        select(BillingEvent)
        .where(BillingEvent.user_id == user.id)
        .order_by(BillingEvent.created_at.desc())
        .limit(20)
    )
    events = events_result.scalars().all()

    return {
        "subscription": {
            "plan_code": plan.code,
            "plan_name": plan.name,
            "status": sub.status if sub else "active",
            "provider": sub.provider if sub else "manual",
            "cancel_at_period_end": sub.cancel_at_period_end if sub else False,
            "current_period_start": (
                sub.current_period_start.isoformat()
                if sub and sub.current_period_start
                else None
            ),
            "current_period_end": (
                sub.current_period_end.isoformat()
                if sub and sub.current_period_end
                else None
            ),
        },
        "entitlements": {
            "max_rooms_per_month": plan.max_rooms_per_month,
            "max_participants_per_room": plan.max_participants_per_room,
            "max_session_minutes": plan.max_session_minutes,
            "max_translated_chars_per_month": plan.max_translated_chars_per_month,
            "allow_transcript_export": plan.allow_transcript_export,
            "allow_team_controls": plan.allow_team_controls,
        },
        "usage": {
            "period": usage.period_ym,
            "rooms_created": usage.rooms_created,
            "translated_characters": usage.translated_characters,
            "session_minutes": usage.session_minutes,
        },
        "billing_history": [
            {
                "id": ev.id,
                "event_type": ev.event_type,
                "plan_code": ev.plan_code,
                "amount_paise": ev.amount_paise,
                "currency": ev.currency,
                "status": ev.status,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in events
        ],
    }


@router.post("/api/billing/checkout")
async def create_checkout_order(
    payload: CheckoutRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    if not settings.razorpay_test_mode:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Live billing is disabled. Enable sandbox/test mode or complete business setup first.",
        )

    plan = get_plan_spec(payload.plan_code)
    rzp = request.app.state.razorpay_client
    order = await rzp.create_order(
        amount_paise=plan.amount_paise,
        currency="INR",
        receipt=f"rt_{user.id[:8]}_{plan.code}",
        notes={"user_id": user.id, "plan_code": plan.code},
    )

    db.add(
        BillingEvent(
            user_id=user.id,
            provider="razorpay",
            event_type="checkout.order_created",
            provider_event_id=order["order_id"],
            plan_code=plan.code,
            amount_paise=plan.amount_paise,
            currency="INR",
            status="created",
        )
    )
    await db.commit()

    return {
        **order,
        "plan_code": plan.code,
        "plan_name": plan.name,
        "test_mode": True,
    }


@router.post("/api/billing/verify")
async def verify_checkout_payment(
    payload: VerifyPaymentRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rzp = request.app.state.razorpay_client
    if not rzp.verify_checkout_signature(
        order_id=payload.order_id,
        payment_id=payload.payment_id,
        signature=payload.signature,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid payment signature.",
        )

    plan = get_plan_spec(payload.plan_code)
    now = datetime.now(timezone.utc)
    period_end = now + timedelta(days=30)

    sub, _ = await get_effective_subscription(db, user.id)
    if sub is None:
        sub = Subscription(user_id=user.id)
        db.add(sub)

    sub.plan_code = plan.code
    sub.status = "active"
    sub.provider = "razorpay"
    sub.provider_order_id = payload.order_id
    sub.provider_subscription_id = payload.payment_id
    sub.current_period_start = now
    sub.current_period_end = period_end
    sub.cancel_at_period_end = False

    db.add(
        BillingEvent(
            user_id=user.id,
            provider="razorpay",
            event_type="payment.verified",
            provider_event_id=payload.payment_id,
            plan_code=plan.code,
            amount_paise=plan.amount_paise,
            currency="INR",
            status="captured",
        )
    )
    await db.commit()

    return {
        "verified": True,
        "plan_code": plan.code,
        "status": "active",
        "current_period_end": period_end.isoformat(),
    }


@router.post("/api/billing/cancel")
async def cancel_subscription(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sub, plan = await get_effective_subscription(db, user.id)
    if sub is None or plan.code == "free":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active paid subscription to cancel.",
        )

    sub.cancel_at_period_end = True
    db.add(
        BillingEvent(
            user_id=user.id,
            provider=sub.provider,
            event_type="subscription.cancel_scheduled",
            plan_code=sub.plan_code,
            amount_paise=0,
            currency="INR",
            status="cancelled",
        )
    )
    await db.commit()
    return {
        "cancelled": True,
        "cancel_at_period_end": True,
        "current_period_end": (
            sub.current_period_end.isoformat() if sub.current_period_end else None
        ),
    }


@router.post("/api/webhooks/razorpay")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: Optional[str] = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    raw_body = await request.body()
    rzp = request.app.state.razorpay_client
    if not rzp.verify_webhook_signature(raw_body, x_razorpay_signature or ""):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Razorpay webhook signature.",
        )

    payload = json.loads(raw_body.decode("utf-8"))
    event_type = payload.get("event", "")
    payment_entity = (
        payload.get("payload", {}).get("payment", {}).get("entity", {})
    )
    notes = payment_entity.get("notes") or {}
    user_id = notes.get("user_id")
    plan_code = notes.get("plan_code", "pro")
    event_id = payment_entity.get("id") or payload.get("account_id")

    if user_id and event_type == "payment.captured":
        existing = await db.execute(
            select(BillingEvent).where(BillingEvent.provider_event_id == event_id)
        )
        if existing.scalar_one_or_none() is None:
            plan = get_plan_spec(plan_code)
            now = datetime.now(timezone.utc)
            sub, _ = await get_effective_subscription(db, user_id)
            if sub:
                sub.plan_code = plan.code
                sub.status = "active"
                sub.current_period_start = now
                sub.current_period_end = now + timedelta(days=30)
                sub.cancel_at_period_end = False

            db.add(
                BillingEvent(
                    user_id=user_id,
                    provider="razorpay",
                    event_type=event_type,
                    provider_event_id=event_id,
                    plan_code=plan.code,
                    amount_paise=int(payment_entity.get("amount", plan.amount_paise)),
                    currency=str(payment_entity.get("currency", "INR")),
                    status="captured",
                )
            )
            await db.commit()

    return {"received": True}
