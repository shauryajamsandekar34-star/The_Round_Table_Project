import asyncio
from datetime import datetime, timezone
import json
import logging
import uuid

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.auth.dependencies import verify_websocket_user
from app.billing.usage import check_translation_quota, increment_translated_chars
from app.config import SUPPORTED_LANGUAGES, get_settings
from app.db.models import Room, RoomParticipant, TranscriptEntry
from .state import ConnectedClient

logger = logging.getLogger(__name__)

router = APIRouter()


async def _dispatch_caption(
    websocket: WebSocket,
    room_code: str,
    room_id: str,
    room_owner_id: str,
    save_transcripts: bool,
    speaker_client_id: str,
    speaker_user_id: str,
    speaker_name: str,
    source_language: str,
    text: str,
    caption_id: str,
    timestamp: str,
) -> None:
    """Translate once per unique target language and deliver non-blockingly."""
    app = websocket.app
    room_manager = app.state.room_manager
    translation_service = app.state.translation_service
    session_factory = app.state.session_factory

    clients = room_manager.get_clients(room_code)
    if not clients:
        return

    unique_targets = list(
        dict.fromkeys(c.caption_language for c in clients)
    )
    non_same_targets = [t for t in unique_targets if t != source_language]
    projected_chars = len(text) * len(non_same_targets)

    quota_ok = True
    if projected_chars > 0:
        async with session_factory() as db:
            quota_ok, _, _ = await check_translation_quota(
                db, room_owner_id, projected_chars
            )

    if quota_ok and non_same_targets:
        batch_results = await translation_service.translate_batch(
            text=text,
            source_language=source_language,
            target_languages=unique_targets,
        )
        # Charge host usage for successfully translated distinct target languages
        billed_targets = sum(
            1
            for t in non_same_targets
            if batch_results.get(t) and batch_results[t].translated and not batch_results[t].cached
        )
        if billed_targets > 0:
            async with session_factory() as db:
                await increment_translated_chars(
                    db, room_owner_id, len(text) * billed_targets
                )
    else:
        batch_results = {}

    if save_transcripts:
        async with session_factory() as db:
            db.add(
                TranscriptEntry(
                    room_id=room_id,
                    speaker_user_id=speaker_user_id,
                    speaker_name=speaker_name,
                    source_language=source_language,
                    original_text=text,
                )
            )
            await db.commit()

    # Deliver personalized caption to every connected participant concurrently
    send_tasks = []
    for target in clients:
        res = batch_results.get(target.caption_language)
        if target.caption_language == source_language:
            translated_text = text
            is_translated = False
            translation_error = None
            provider = "original"
        elif not quota_ok:
            translated_text = text
            is_translated = False
            translation_error = "Host monthly translation quota reached."
            provider = "quota"
        elif res is not None:
            translated_text = res.text
            is_translated = res.translated
            translation_error = res.error
            provider = res.provider
        else:
            translated_text = text
            is_translated = False
            translation_error = None
            provider = "original"

        outgoing = {
            "type": "caption",
            "caption_id": caption_id,
            "speaker_id": speaker_client_id,
            "speaker": speaker_name,
            "source_language": source_language,
            "target_language": target.caption_language,
            "original_text": text,
            "text": translated_text,
            "translated": is_translated,
            "provider": provider,
            "translation_error": translation_error,
            "timestamp": timestamp,
        }
        send_tasks.append(
            room_manager.send_to_client(room_code, target.client_id, outgoing)
        )

    if send_tasks:
        await asyncio.gather(*send_tasks, return_exceptions=True)


@router.websocket("/ws/{room_code}")
async def websocket_endpoint(
    websocket: WebSocket,
    room_code: str,
) -> None:
    settings = get_settings()
    normalized_code = room_code.strip().upper()

    user = await verify_websocket_user(websocket)
    if user is None:
        await websocket.close(code=4001, reason="Authentication required")
        return

    session_factory = websocket.app.state.session_factory
    room_manager = websocket.app.state.room_manager

    async with session_factory() as db:
        result = await db.execute(
            select(Room).where(Room.code == normalized_code)
        )
        room = result.scalar_one_or_none()

        if room is None or not room.is_active:
            await websocket.close(code=4004, reason="Room not found or ended")
            return

        if room.expires_at is not None:
            exp = (
                room.expires_at
                if room.expires_at.tzinfo is not None
                else room.expires_at.replace(tzinfo=timezone.utc)
            )
            if exp <= datetime.now(timezone.utc):
                room.is_active = False
                room.ended_at = datetime.now(timezone.utc)
                await db.commit()
                await websocket.close(
                    code=4004, reason="Room session time limit reached"
                )
                return

        if room.is_locked and room.owner_id != user.id:
            await websocket.close(code=4003, reason="Room is locked by host")
            return

        client_id = (
            websocket.query_params.get("client_id", "").strip()
            or user.id
        )
        current_count = room_manager.room_participant_count(
            normalized_code, exclude_client_id=client_id
        )
        if current_count >= room.max_participants:
            await websocket.close(
                code=4008,
                reason=f"Room capacity limit reached ({room.max_participants})",
            )
            return

        name = (
            websocket.query_params.get("name", "").strip()
            or user.display_name
            or "Participant"
        )[:80]
        language = websocket.query_params.get(
            "language", user.preferred_speak_lang
        ).strip()
        if language not in SUPPORTED_LANGUAGES:
            language = "en"

        caption_language = websocket.query_params.get(
            "caption_language", user.preferred_caption_lang
        ).strip()
        if caption_language not in SUPPORTED_LANGUAGES:
            caption_language = "hi"

        role = "host" if room.owner_id == user.id else "participant"
        participant_record = RoomParticipant(
            room_id=room.id,
            user_id=user.id,
            display_name=name,
            role=role,
            speak_language=language,
            caption_language=caption_language,
        )
        db.add(participant_record)
        await db.commit()
        await db.refresh(participant_record)

        room_id = room.id
        room_title = room.title
        room_owner_id = room.owner_id
        save_transcripts = room.save_transcripts
        participant_row_id = participant_record.id

    await websocket.accept()

    conn_uid = uuid.uuid4().hex
    client = ConnectedClient(
        client_id=client_id,
        conn_uid=conn_uid,
        user_id=user.id,
        name=name,
        role=role,
        language=language,
        caption_language=caption_language,
        websocket=websocket,
    )
    await room_manager.join(normalized_code, client)

    await websocket.send_json(
        {
            "type": "connected",
            "client_id": client_id,
            "user_id": user.id,
            "role": role,
            "room": normalized_code,
            "room_title": room_title,
        }
    )
    await room_manager.broadcast(
        normalized_code,
        room_manager.participants_payload(normalized_code),
    )

    background_tasks: set[asyncio.Task] = set()

    try:
        while True:
            raw_text = await websocket.receive_text()
            if len(raw_text.encode("utf-8")) > settings.ws_max_message_bytes:
                await websocket.send_json(
                    {"type": "error", "message": "Message exceeds size limit."}
                )
                continue

            try:
                message = json.loads(raw_text)
            except json.JSONDecodeError:
                await websocket.send_json(
                    {"type": "error", "message": "Invalid JSON message."}
                )
                continue

            message_type = str(message.get("type", "")).strip()

            if message_type == "ping":
                async with session_factory() as db:
                    room_row = await db.get(Room, room_id)
                    if room_row and room_row.expires_at is not None:
                        exp = (
                            room_row.expires_at
                            if room_row.expires_at.tzinfo is not None
                            else room_row.expires_at.replace(tzinfo=timezone.utc)
                        )
                        if exp <= datetime.now(timezone.utc):
                            room_row.is_active = False
                            room_row.ended_at = datetime.now(timezone.utc)
                            await db.commit()
                            await room_manager.broadcast(
                                normalized_code,
                                {
                                    "type": "room_ended",
                                    "message": "Session duration limit reached for the host's plan.",
                                },
                            )
                            break
                await websocket.send_json({"type": "pong"})

            elif message_type == "settings":
                new_name = str(message.get("name", "")).strip()[:80] or None
                new_lang = str(message.get("language", "")).strip()
                new_cap_lang = str(message.get("caption_language", "")).strip()

                updated = room_manager.update_settings(
                    normalized_code,
                    client_id,
                    name=new_name,
                    language=new_lang if new_lang in SUPPORTED_LANGUAGES else None,
                    caption_language=(
                        new_cap_lang if new_cap_lang in SUPPORTED_LANGUAGES else None
                    ),
                )
                if updated:
                    await room_manager.broadcast(
                        normalized_code,
                        room_manager.participants_payload(normalized_code),
                    )

            elif message_type in ("caption", "transcript"):
                text = str(message.get("text", "")).strip()
                if not text:
                    continue
                text = text[:1000]

                active_client = next(
                    (
                        c
                        for c in room_manager.get_clients(normalized_code)
                        if c.client_id == client_id
                    ),
                    None,
                )
                if not active_client:
                    continue

                source_lang = str(
                    message.get("source_language") or active_client.language
                ).strip()
                if source_lang not in SUPPORTED_LANGUAGES:
                    source_lang = active_client.language

                caption_id = str(message.get("caption_id") or uuid.uuid4())
                timestamp = str(
                    message.get("timestamp")
                    or datetime.now(timezone.utc).isoformat()
                )

                # Check live DB save_transcripts & expiry flags
                async with session_factory() as db:
                    room_row = await db.get(Room, room_id)
                    if room_row is None or not room_row.is_active:
                        await websocket.send_json(
                            {"type": "room_ended", "message": "Room has ended."}
                        )
                        break
                    if room_row.expires_at is not None:
                        exp = (
                            room_row.expires_at
                            if room_row.expires_at.tzinfo is not None
                            else room_row.expires_at.replace(tzinfo=timezone.utc)
                        )
                        if exp <= datetime.now(timezone.utc):
                            room_row.is_active = False
                            room_row.ended_at = datetime.now(timezone.utc)
                            await db.commit()
                            await room_manager.broadcast(
                                normalized_code,
                                {
                                    "type": "room_ended",
                                    "message": "Session duration limit reached for the host's plan.",
                                },
                            )
                            break
                    current_save_transcripts = room_row.save_transcripts

                task = asyncio.create_task(
                    _dispatch_caption(
                        websocket=websocket,
                        room_code=normalized_code,
                        room_id=room_id,
                        room_owner_id=room_owner_id,
                        save_transcripts=current_save_transcripts,
                        speaker_client_id=client_id,
                        speaker_user_id=user.id,
                        speaker_name=active_client.name,
                        source_language=source_lang,
                        text=text,
                        caption_id=caption_id,
                        timestamp=timestamp,
                    )
                )
                background_tasks.add(task)
                task.add_done_callback(background_tasks.discard)

            elif message_type == "reaction":
                reaction = str(message.get("reaction", "")).strip()[:16]
                if not reaction:
                    continue
                await room_manager.broadcast(
                    normalized_code,
                    {
                        "type": "reaction",
                        "client_id": client_id,
                        "name": client.name,
                        "reaction": reaction,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                )

    except WebSocketDisconnect:
        logger.debug("Client %s disconnected from room %s", client_id, normalized_code)
    except Exception as exc:
        logger.warning("WebSocket loop error in room %s: %s", normalized_code, exc)
    finally:
        for task in list(background_tasks):
            task.cancel()

        async with session_factory() as db:
            p_row = await db.get(RoomParticipant, participant_row_id)
            if p_row and p_row.left_at is None:
                p_row.left_at = datetime.now(timezone.utc)
                await db.commit()

        removed = await room_manager.leave(normalized_code, client_id, conn_uid)
        if removed and room_manager.room_participant_count(normalized_code) > 0:
            await room_manager.broadcast(
                normalized_code,
                room_manager.participants_payload(normalized_code),
            )
