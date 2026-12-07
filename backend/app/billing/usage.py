from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import UsageRecord
from .plans import PlanSpec, get_effective_subscription


def current_period_ym() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


async def get_or_create_usage(
    db: AsyncSession,
    user_id: str,
    period_ym: str | None = None,
) -> UsageRecord:
    ym = period_ym or current_period_ym()
    result = await db.execute(
        select(UsageRecord).where(
            UsageRecord.user_id == user_id,
            UsageRecord.period_ym == ym,
        )
    )
    record = result.scalar_one_or_none()
    if record is None:
        record = UsageRecord(user_id=user_id, period_ym=ym)
        db.add(record)
        await db.commit()
        await db.refresh(record)
    return record


async def check_room_creation_allowed(
    db: AsyncSession,
    user_id: str,
) -> tuple[bool, PlanSpec, UsageRecord, str | None]:
    _, plan = await get_effective_subscription(db, user_id)
    usage = await get_or_create_usage(db, user_id)
    if usage.rooms_created >= plan.max_rooms_per_month:
        return (
            False,
            plan,
            usage,
            f"Monthly room limit reached ({plan.max_rooms_per_month} on {plan.name} plan). Upgrade to create more rooms.",
        )
    return True, plan, usage, None


async def check_translation_quota(
    db: AsyncSession,
    user_id: str,
    projected_chars: int,
) -> tuple[bool, PlanSpec, UsageRecord]:
    _, plan = await get_effective_subscription(db, user_id)
    usage = await get_or_create_usage(db, user_id)
    allowed = (usage.translated_characters + max(0, projected_chars)) <= plan.max_translated_chars_per_month
    return allowed, plan, usage


async def increment_room_usage(db: AsyncSession, user_id: str) -> None:
    usage = await get_or_create_usage(db, user_id)
    usage.rooms_created += 1
    await db.commit()


async def increment_translated_chars(
    db: AsyncSession,
    user_id: str,
    chars: int,
) -> None:
    if chars <= 0:
        return
    usage = await get_or_create_usage(db, user_id)
    usage.translated_characters += chars
    await db.commit()
