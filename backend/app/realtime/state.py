import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import logging
from typing import Any, Dict, List, Optional
import uuid

from fastapi import WebSocket

logger = logging.getLogger(__name__)


@dataclass
class ConnectedClient:
    client_id: str
    conn_uid: str
    user_id: str
    name: str
    role: str
    language: str
    caption_language: str
    websocket: WebSocket
    joined_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class RoomManager:
    """Manages active WebSocket connections, presence, and optional Redis Pub/Sub."""

    def __init__(self, redis_url: str = "") -> None:
        self.redis_url = redis_url.strip()
        self._rooms: Dict[str, Dict[str, ConnectedClient]] = {}
        self._redis = None
        self._pubsub_task: Optional[asyncio.Task] = None
        self._instance_id = uuid.uuid4().hex[:8]

    @property
    def redis_enabled(self) -> bool:
        return self._redis is not None

    async def startup(self) -> None:
        if not self.redis_url:
            return
        try:
            import redis.asyncio as aioredis

            self._redis = aioredis.from_url(
                self.redis_url,
                decode_responses=True,
            )
            await self._redis.ping()
            self._pubsub_task = asyncio.create_task(self._listen_redis())
            logger.info("Connected to Redis Pub/Sub for multi-instance room sync.")
        except Exception as exc:
            logger.warning(
                "Redis unavailable (%s); continuing with single-instance room state.",
                exc,
            )
            self._redis = None

    async def shutdown(self) -> None:
        if self._pubsub_task:
            self._pubsub_task.cancel()
            try:
                await self._pubsub_task
            except asyncio.CancelledError:
                pass
        if self._redis:
            await self._redis.aclose()
            self._redis = None

    async def _listen_redis(self) -> None:
        if not self._redis:
            return
        pubsub = self._redis.pubsub()
        await pubsub.psubscribe("roundtable:room:*")
        try:
            async for item in pubsub.listen():
                if item.get("type") != "pmessage":
                    continue
                try:
                    envelope = json.loads(item["data"])
                    if envelope.get("origin") == self._instance_id:
                        continue
                    room_code = envelope["room_code"]
                    payload = envelope["payload"]
                    await self._send_local_broadcast(room_code, payload)
                except Exception as exc:
                    logger.debug("Redis pubsub message error: %s", exc)
        except asyncio.CancelledError:
            await pubsub.punsubscribe("roundtable:room:*")
            await pubsub.aclose()
            raise

    def active_room_count(self) -> int:
        return len(self._rooms)

    def room_participant_count(
        self,
        room_code: str,
        exclude_client_id: Optional[str] = None,
    ) -> int:
        clients = self._rooms.get(room_code, {})
        if not exclude_client_id:
            return len(clients)
        return sum(1 for cid in clients if cid != exclude_client_id)

    def get_clients(self, room_code: str) -> List[ConnectedClient]:
        return list(self._rooms.get(room_code, {}).values())

    async def join(self, room_code: str, client: ConnectedClient) -> None:
        room = self._rooms.setdefault(room_code, {})
        previous = room.get(client.client_id)
        room[client.client_id] = client

        if previous and previous.websocket is not client.websocket:
            try:
                await previous.websocket.close(
                    code=4009,
                    reason="Replaced by a newer connection",
                )
            except Exception:
                pass

    async def leave(self, room_code: str, client_id: str, conn_uid: str) -> bool:
        """Remove client only if conn_uid matches current socket (prevents reconnect race)."""
        room = self._rooms.get(room_code)
        if not room:
            return False

        current = room.get(client_id)
        if not current or current.conn_uid != conn_uid:
            return False

        room.pop(client_id, None)
        if not room:
            self._rooms.pop(room_code, None)
        return True

    def update_settings(
        self,
        room_code: str,
        client_id: str,
        name: Optional[str] = None,
        language: Optional[str] = None,
        caption_language: Optional[str] = None,
    ) -> Optional[ConnectedClient]:
        client = self._rooms.get(room_code, {}).get(client_id)
        if not client:
            return None
        if name:
            client.name = name
        if language:
            client.language = language
        if caption_language:
            client.caption_language = caption_language
        return client

    def participants_payload(self, room_code: str) -> Dict[str, Any]:
        return {
            "type": "participants",
            "participants": [
                {
                    "client_id": c.client_id,
                    "user_id": c.user_id,
                    "name": c.name,
                    "role": c.role,
                    "language": c.language,
                    "caption_language": c.caption_language,
                }
                for c in self.get_clients(room_code)
            ],
        }

    async def send_to_client(
        self,
        room_code: str,
        client_id: str,
        payload: Dict[str, Any],
    ) -> bool:
        client = self._rooms.get(room_code, {}).get(client_id)
        if not client:
            return False
        try:
            await client.websocket.send_json(payload)
            return True
        except Exception:
            await self.leave(room_code, client_id, client.conn_uid)
            return False

    async def _send_local_broadcast(
        self,
        room_code: str,
        payload: Dict[str, Any],
        exclude_client_id: Optional[str] = None,
    ) -> None:
        stale: List[ConnectedClient] = []
        for client in self.get_clients(room_code):
            if client.client_id == exclude_client_id:
                continue
            try:
                await client.websocket.send_json(payload)
            except Exception:
                stale.append(client)

        for client in stale:
            await self.leave(room_code, client.client_id, client.conn_uid)

    async def broadcast(
        self,
        room_code: str,
        payload: Dict[str, Any],
        exclude_client_id: Optional[str] = None,
    ) -> None:
        await self._send_local_broadcast(room_code, payload, exclude_client_id)
        if self._redis and exclude_client_id is None:
            try:
                await self._redis.publish(
                    f"roundtable:room:{room_code}",
                    json.dumps(
                        {
                            "origin": self._instance_id,
                            "room_code": room_code,
                            "payload": payload,
                        }
                    ),
                )
            except Exception as exc:
                logger.debug("Redis publish error: %s", exc)

    async def kick_user(self, room_code: str, target_client_id: str) -> bool:
        room = self._rooms.get(room_code, {})
        client = room.get(target_client_id)
        if not client:
            return False
        try:
            await client.websocket.send_json(
                {"type": "kicked", "reason": "Removed by room host."}
            )
            await client.websocket.close(code=4003, reason="Removed by room host")
        except Exception:
            pass
        await self.leave(room_code, target_client_id, client.conn_uid)
        await self.broadcast(room_code, self.participants_payload(room_code))
        return True
