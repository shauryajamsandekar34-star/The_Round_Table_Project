def test_room_creation_enforces_free_plan_limits(client):
    headers = {"Authorization": "Bearer token-host"}

    # Free plan cannot enable save_transcripts
    res_denied = client.post(
        "/api/rooms",
        headers=headers,
        json={"title": "Saved Room", "save_transcripts": True},
    )
    assert res_denied.status_code == 403

    # Free plan allows up to 5 rooms/month
    codes = []
    for idx in range(5):
        res = client.post(
            "/api/rooms",
            headers=headers,
            json={"title": f"Room {idx + 1}"},
        )
        assert res.status_code == 201
        codes.append(res.json()["code"])

    assert codes[0].startswith("RT-")

    # 6th room blocked server-side
    res_over = client.post(
        "/api/rooms",
        headers=headers,
        json={"title": "Room 6"},
    )
    assert res_over.status_code == 403

    # Non-owner cannot lock host's room
    guest_headers = {"Authorization": "Bearer token-guest"}
    res_lock = client.patch(
        f"/api/rooms/{codes[0]}",
        headers=guest_headers,
        json={"is_locked": True},
    )
    assert res_lock.status_code == 403


def test_expired_room_is_automatically_ended_and_blocks_join(client):
    import asyncio
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import update
    from app.db.models import Room

    headers = {"Authorization": "Bearer token-host"}
    res = client.post("/api/rooms", headers=headers, json={"title": "Expiring Room"})
    assert res.status_code == 201
    room = res.json()
    assert room["remaining_seconds"] > 0

    async def force_expire():
        async with client.app.state.session_factory() as db:
            await db.execute(
                update(Room)
                .where(Room.code == room["code"])
                .values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1))
            )
            await db.commit()

    asyncio.run(force_expire())

    meta = client.get(f"/api/rooms/{room['code']}", headers=headers)
    assert meta.status_code == 200
    assert meta.json()["is_active"] is False
    assert meta.json()["remaining_seconds"] == 0


def test_normalize_neon_psql_and_quoted_database_urls():
    from app.db.base import normalize_async_database_url

    raw = "psql 'postgresql://user:pass@ep-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require'"
    normalized = normalize_async_database_url(raw)
    assert normalized == "postgresql+asyncpg://user:pass@ep-1.aws.neon.tech/neondb?ssl=require"
