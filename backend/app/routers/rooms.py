from datetime import datetime, timedelta, timezone
import secrets
import string
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, get_db
from app.billing.plans import get_effective_subscription
from app.billing.usage import check_room_creation_allowed, increment_room_usage
from app.db.models import Room, RoomParticipant, TranscriptEntry, User

router = APIRouter(prefix="/api/rooms", tags=["rooms"])

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _remaining_seconds(room: Room) -> Optional[int]:
    if not room.is_active or room.expires_at is None:
        return 0 if not room.is_active else None
    delta = (_as_utc(room.expires_at) - datetime.now(timezone.utc)).total_seconds()
    return max(0, int(delta))


async def _expire_room_if_needed(
    db: AsyncSession,
    room: Room,
    room_manager=None,
) -> bool:
    if not room.is_active or room.expires_at is None:
        return False
    now = datetime.now(timezone.utc)
    if _as_utc(room.expires_at) <= now:
        room.is_active = False
        room.ended_at = now
        await db.commit()
        if room_manager is not None:
            await room_manager.broadcast(
                room.code,
                {
                    "type": "room_ended",
                    "message": "Session duration limit reached for the host's plan.",
                },
            )
        return True
    return False


def _generate_room_code() -> str:
    suffix = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
    return f"RT-{suffix}"


class CreateRoomRequest(BaseModel):
    title: str = Field(default="Team Roundtable", min_length=1, max_length=120)
    save_transcripts: bool = False


class UpdateRoomRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    is_locked: Optional[bool] = None
    is_active: Optional[bool] = None
    save_transcripts: Optional[bool] = None


class KickRequest(BaseModel):
    client_id: str = Field(min_length=1, max_length=128)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_room(
    payload: CreateRoomRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    allowed, plan, _, reason = await check_room_creation_allowed(db, user.id)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=reason,
        )

    if payload.save_transcripts and not plan.allow_transcript_export:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Saving transcripts requires the Pro or Team plan.",
        )

    code = _generate_room_code()
    for _ in range(5):
        existing = await db.execute(select(Room).where(Room.code == code))
        if existing.scalar_one_or_none() is None:
            break
        code = _generate_room_code()

    now = datetime.now(timezone.utc)
    room = Room(
        code=code,
        title=payload.title.strip(),
        owner_id=user.id,
        max_participants=plan.max_participants_per_room,
        save_transcripts=payload.save_transcripts,
        expires_at=now + timedelta(minutes=plan.max_session_minutes),
    )
    db.add(room)
    await db.commit()
    await db.refresh(room)

    await increment_room_usage(db, user.id)

    return {
        "id": room.id,
        "code": room.code,
        "title": room.title,
        "is_active": room.is_active,
        "is_locked": room.is_locked,
        "max_participants": room.max_participants,
        "save_transcripts": room.save_transcripts,
        "created_at": room.created_at.isoformat(),
        "expires_at": room.expires_at.isoformat() if room.expires_at else None,
        "remaining_seconds": _remaining_seconds(room),
    }


@router.get("")
async def list_recent_rooms(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List recent rooms created or joined by the current user."""
    joined_subq = select(RoomParticipant.room_id).where(
        RoomParticipant.user_id == user.id
    )
    result = await db.execute(
        select(Room)
        .where(or_(Room.owner_id == user.id, Room.id.in_(joined_subq)))
        .order_by(Room.created_at.desc())
        .limit(20)
    )
    rooms = result.scalars().all()
    room_manager = request.app.state.room_manager
    for r in rooms:
        await _expire_room_if_needed(db, r, room_manager)

    return {
        "rooms": [
            {
                "id": r.id,
                "code": r.code,
                "title": r.title,
                "is_owner": r.owner_id == user.id,
                "is_active": r.is_active,
                "is_locked": r.is_locked,
                "max_participants": r.max_participants,
                "active_participants": room_manager.room_participant_count(r.code),
                "save_transcripts": r.save_transcripts,
                "created_at": r.created_at.isoformat(),
                "expires_at": r.expires_at.isoformat() if r.expires_at else None,
                "remaining_seconds": _remaining_seconds(r),
            }
            for r in rooms
        ]
    }


@router.get("/{room_code}")
async def get_room_details(
    room_code: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    code = room_code.strip().upper()
    result = await db.execute(select(Room).where(Room.code == code))
    room = result.scalar_one_or_none()
    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Room not found. Check the room code and try again.",
        )

    room_manager = request.app.state.room_manager
    await _expire_room_if_needed(db, room, room_manager)

    return {
        "id": room.id,
        "code": room.code,
        "title": room.title,
        "is_owner": room.owner_id == user.id,
        "is_active": room.is_active,
        "is_locked": room.is_locked,
        "max_participants": room.max_participants,
        "active_participants": room_manager.room_participant_count(room.code),
        "save_transcripts": room.save_transcripts,
        "created_at": room.created_at.isoformat(),
        "expires_at": room.expires_at.isoformat() if room.expires_at else None,
        "remaining_seconds": _remaining_seconds(room),
    }


@router.patch("/{room_code}")
async def update_room(
    room_code: str,
    payload: UpdateRoomRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    code = room_code.strip().upper()
    result = await db.execute(select(Room).where(Room.code == code))
    room = result.scalar_one_or_none()
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found.")
    if room.owner_id != user.id:
        raise HTTPException(status_code=403, detail="Only the room host can update room controls.")

    if payload.title is not None:
        room.title = payload.title.strip()
    if payload.is_locked is not None:
        room.is_locked = payload.is_locked
    if payload.save_transcripts is not None:
        if payload.save_transcripts:
            _, plan = await get_effective_subscription(db, user.id)
            if not plan.allow_transcript_export:
                raise HTTPException(
                    status_code=403,
                    detail="Saving transcripts requires Pro or Team plan.",
                )
        room.save_transcripts = payload.save_transcripts
    if payload.is_active is not None:
        room.is_active = payload.is_active
        if not payload.is_active:
            room.ended_at = datetime.now(timezone.utc)
            await request.app.state.room_manager.broadcast(
                code,
                {"type": "room_ended", "message": "Host ended the session."},
            )

    await db.commit()
    await db.refresh(room)

    await request.app.state.room_manager.broadcast(
        code,
        {
            "type": "room_state",
            "is_locked": room.is_locked,
            "is_active": room.is_active,
            "save_transcripts": room.save_transcripts,
        },
    )

    return {
        "code": room.code,
        "title": room.title,
        "is_active": room.is_active,
        "is_locked": room.is_locked,
        "save_transcripts": room.save_transcripts,
    }


@router.post("/{room_code}/kick")
async def kick_participant(
    room_code: str,
    payload: KickRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    code = room_code.strip().upper()
    result = await db.execute(select(Room).where(Room.code == code))
    room = result.scalar_one_or_none()
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found.")
    if room.owner_id != user.id:
        raise HTTPException(status_code=403, detail="Only the room host can remove participants.")

    kicked = await request.app.state.room_manager.kick_user(code, payload.client_id)
    if not kicked:
        raise HTTPException(status_code=404, detail="Participant not connected.")
    return {"kicked": True, "client_id": payload.client_id}


@router.get("/{room_code}/transcripts")
async def get_room_transcripts(
    room_code: str,
    format: str = Query(default="json", pattern="^(json|txt|md)$"),
    q: str = Query(default="", max_length=120),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    code = room_code.strip().upper()
    result = await db.execute(select(Room).where(Room.code == code))
    room = result.scalar_one_or_none()
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found.")

    # Verify user is owner or participated in the room
    if room.owner_id != user.id:
        part = await db.execute(
            select(RoomParticipant).where(
                RoomParticipant.room_id == room.id,
                RoomParticipant.user_id == user.id,
            )
        )
        if part.scalar_one_or_none() is None:
            raise HTTPException(status_code=403, detail="Access denied to room transcripts.")

    _, plan = await get_effective_subscription(db, user.id)
    if not plan.allow_transcript_export:
        raise HTTPException(
            status_code=403,
            detail="Transcript export requires the Pro or Team plan.",
        )

    stmt = (
        select(TranscriptEntry)
        .where(TranscriptEntry.room_id == room.id)
        .order_by(TranscriptEntry.created_at.asc())
    )
    if q.strip():
        stmt = stmt.where(TranscriptEntry.original_text.ilike(f"%{q.strip()}%"))

    entries = (await db.execute(stmt)).scalars().all()

    if format == "txt":
        lines = [
            f"[{e.created_at.strftime('%H:%M:%S')}] {e.speaker_name} ({e.source_language}): {e.original_text}"
            for e in entries
        ]
        return Response(
            content="\n".join(lines),
            media_type="text/plain; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{code}-transcript.txt"'
            },
        )

    if format == "md":
        lines = [f"# {room.title} ({code})", ""]
        for e in entries:
            lines.append(
                f"- **{e.speaker_name}** (`{e.source_language}`, {e.created_at.strftime('%H:%M:%S')}): {e.original_text}"
            )
        return Response(
            content="\n".join(lines),
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{code}-transcript.md"'
            },
        )

    return {
        "room_code": room.code,
        "room_title": room.title,
        "entries": [
            {
                "id": e.id,
                "speaker_name": e.speaker_name,
                "source_language": e.source_language,
                "original_text": e.original_text,
                "created_at": e.created_at.isoformat(),
            }
            for e in entries
        ],
    }


@router.delete("/{room_code}/transcripts")
async def delete_room_transcripts(
    room_code: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    code = room_code.strip().upper()
    result = await db.execute(select(Room).where(Room.code == code))
    room = result.scalar_one_or_none()
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found.")
    if room.owner_id != user.id:
        raise HTTPException(status_code=403, detail="Only the room host can delete transcripts.")

    await db.execute(
        delete(TranscriptEntry).where(TranscriptEntry.room_id == room.id)
    )
    await db.commit()
    return {"deleted": True}
