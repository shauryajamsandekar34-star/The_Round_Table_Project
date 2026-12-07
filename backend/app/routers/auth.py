from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, get_db
from app.config import SUPPORTED_LANGUAGES
from app.db.models import Subscription, UsageRecord, User

router = APIRouter(prefix="/api/auth", tags=["auth"])


class ProfileUpdateRequest(BaseModel):
    display_name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    preferred_speak_lang: Optional[str] = Field(default=None, max_length=10)
    preferred_caption_lang: Optional[str] = Field(default=None, max_length=10)


@router.get("/me")
async def get_me(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return authenticated user profile, active plan, and current month usage."""
    sub_result = await db.execute(
        select(Subscription)
        .where(Subscription.user_id == user.id)
        .order_by(Subscription.created_at.desc())
    )
    sub = sub_result.scalars().first()

    period_ym = datetime.now(timezone.utc).strftime("%Y-%m")
    usage_result = await db.execute(
        select(UsageRecord).where(
            UsageRecord.user_id == user.id,
            UsageRecord.period_ym == period_ym,
        )
    )
    usage = usage_result.scalar_one_or_none()

    return {
        "id": user.id,
        "firebase_uid": user.firebase_uid,
        "email": user.email,
        "display_name": user.display_name,
        "email_verified": user.email_verified,
        "preferred_speak_lang": user.preferred_speak_lang,
        "preferred_caption_lang": user.preferred_caption_lang,
        "subscription": {
            "plan_code": sub.plan_code if sub else "free",
            "status": sub.status if sub else "active",
            "cancel_at_period_end": sub.cancel_at_period_end if sub else False,
            "current_period_end": (
                sub.current_period_end.isoformat()
                if sub and sub.current_period_end
                else None
            ),
        },
        "usage": {
            "period": period_ym,
            "rooms_created": usage.rooms_created if usage else 0,
            "translated_characters": usage.translated_characters if usage else 0,
            "session_minutes": usage.session_minutes if usage else 0,
        },
    }


@router.patch("/profile")
async def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update display name and default language preferences."""
    if payload.display_name is not None:
        cleaned = payload.display_name.strip()
        if not cleaned:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Display name cannot be blank.",
            )
        user.display_name = cleaned

    if payload.preferred_speak_lang is not None:
        if payload.preferred_speak_lang not in SUPPORTED_LANGUAGES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported speaking language.",
            )
        user.preferred_speak_lang = payload.preferred_speak_lang

    if payload.preferred_caption_lang is not None:
        if payload.preferred_caption_lang not in SUPPORTED_LANGUAGES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported caption language.",
            )
        user.preferred_caption_lang = payload.preferred_caption_lang

    await db.commit()
    await db.refresh(user)

    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "preferred_speak_lang": user.preferred_speak_lang,
        "preferred_caption_lang": user.preferred_caption_lang,
        "email_verified": user.email_verified,
    }


@router.delete("/account")
async def delete_account(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete user data, owned rooms, and transcripts from Roundtable DB."""
    await db.delete(user)
    await db.commit()
    return {"deleted": True}
