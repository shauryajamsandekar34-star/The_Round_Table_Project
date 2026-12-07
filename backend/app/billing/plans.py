from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Subscription


@dataclass(frozen=True, slots=True)
class PlanSpec:
    code: str
    name: str
    tagline: str
    price_inr_monthly: int
    price_usd_monthly: int
    max_rooms_per_month: int
    max_participants_per_room: int
    max_session_minutes: int
    max_translated_chars_per_month: int
    allow_transcript_export: bool
    allow_team_controls: bool
    features: List[str]

    @property
    def amount_paise(self) -> int:
        return self.price_inr_monthly * 100


PLANS: Dict[str, PlanSpec] = {
    "free": PlanSpec(
        code="free",
        name="Free",
        tagline="For trying live multilingual conversations with small groups.",
        price_inr_monthly=0,
        price_usd_monthly=0,
        max_rooms_per_month=5,
        max_participants_per_room=4,
        max_session_minutes=30,
        max_translated_chars_per_month=15_000,
        allow_transcript_export=False,
        allow_team_controls=False,
        features=[
            "Up to 5 rooms per month",
            "Up to 4 participants per room",
            "30-minute session cap",
            "15,000 translated characters/month",
            "All 8 Indian & English languages",
        ],
    ),
    "pro": PlanSpec(
        code="pro",
        name="Pro",
        tagline="For creators, educators, and professionals hosting regular sessions.",
        price_inr_monthly=499,
        price_usd_monthly=9,
        max_rooms_per_month=100,
        max_participants_per_room=15,
        max_session_minutes=180,
        max_translated_chars_per_month=500_000,
        allow_transcript_export=True,
        allow_team_controls=False,
        features=[
            "100 rooms per month",
            "Up to 15 participants per room",
            "3-hour session duration",
            "500,000 translated characters/month",
            "Opt-in transcript saving & TXT/MD export",
            "Room lock & host controls",
        ],
    ),
    "team": PlanSpec(
        code="team",
        name="Team",
        tagline="For organizations, classrooms, and recurring multilingual meetings.",
        price_inr_monthly=1999,
        price_usd_monthly=29,
        max_rooms_per_month=500,
        max_participants_per_room=50,
        max_session_minutes=480,
        max_translated_chars_per_month=2_500_000,
        allow_transcript_export=True,
        allow_team_controls=True,
        features=[
            "500 rooms per month",
            "Up to 50 participants per room",
            "8-hour session duration",
            "2,500,000 translated characters/month",
            "Transcript export & searchable history",
            "Priority moderation & workspace controls",
        ],
    ),
}


def get_plan_spec(plan_code: str) -> PlanSpec:
    return PLANS.get(plan_code, PLANS["free"])


async def get_effective_subscription(
    db: AsyncSession,
    user_id: str,
) -> tuple[Subscription | None, PlanSpec]:
    """Return user's active subscription, automatically expiring past-due periods."""
    result = await db.execute(
        select(Subscription)
        .where(Subscription.user_id == user_id)
        .order_by(Subscription.created_at.desc())
    )
    sub = result.scalars().first()
    if sub is None:
        return None, PLANS["free"]

    now = datetime.now(timezone.utc)
    if sub.plan_code != "free" and sub.current_period_end is not None:
        period_end = (
            sub.current_period_end
            if sub.current_period_end.tzinfo is not None
            else sub.current_period_end.replace(tzinfo=timezone.utc)
        )
        if period_end <= now:
            sub.status = "expired"
            sub.plan_code = "free"
            await db.commit()
            await db.refresh(sub)

    if sub.status in ("expired",):
        return sub, PLANS["free"]

    return sub, get_plan_spec(sub.plan_code)
