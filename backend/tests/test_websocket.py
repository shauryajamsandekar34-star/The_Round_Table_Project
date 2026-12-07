import pytest
from starlette.websockets import WebSocketDisconnect


def test_websocket_requires_authentication(client):
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/ws/RT-FAKE12"):
            pass
    assert exc_info.value.code == 4001


def test_websocket_live_caption_translation_and_ping(client):
    host_headers = {"Authorization": "Bearer token-host"}
    room_res = client.post(
        "/api/rooms",
        headers=host_headers,
        json={"title": "Live Test Room"},
    )
    assert room_res.status_code == 201
    room_code = room_res.json()["code"]

    with client.websocket_connect(
        f"/ws/{room_code}?token=token-host&name=Aarav&language=en&caption_language=en"
    ) as ws_host:
        connected_host = ws_host.receive_json()
        assert connected_host["type"] == "connected"
        participants_1 = ws_host.receive_json()
        assert participants_1["type"] == "participants"

        with client.websocket_connect(
            f"/ws/{room_code}?token=token-guest&name=Priya&language=hi&caption_language=hi"
        ) as ws_guest:
            connected_guest = ws_guest.receive_json()
            assert connected_guest["type"] == "connected"

            # Drain participants broadcast on both sockets
            p_host = ws_host.receive_json()
            p_guest = ws_guest.receive_json()
            assert len(p_host["participants"]) == 2
            assert len(p_guest["participants"]) == 2

            # Host sends a caption in English
            ws_host.send_json(
                {
                    "type": "caption",
                    "text": "Good morning team",
                    "source_language": "en",
                    "caption_id": "cap-1",
                }
            )

            cap_host = ws_host.receive_json()
            cap_guest = ws_guest.receive_json()

            assert cap_host["type"] == "caption"
            assert cap_host["translated"] is False
            assert cap_host["text"] == "Good morning team"

            assert cap_guest["type"] == "caption"
            assert cap_guest["translated"] is True
            assert cap_guest["original_text"] == "Good morning team"
            assert cap_guest["text"] == "[hi] Good morning team"

            # Ping / Pong heartbeat
            ws_host.send_json({"type": "ping"})
            assert ws_host.receive_json() == {"type": "pong"}

    # Locked room blocks non-owner guest with 4003
    lock_res = client.patch(
        f"/api/rooms/{room_code}",
        headers=host_headers,
        json={"is_locked": True},
    )
    assert lock_res.status_code == 200
    with pytest.raises(WebSocketDisconnect) as exc_locked:
        with client.websocket_connect(
            f"/ws/{room_code}?token=token-guest&name=Priya"
        ):
            pass
    assert exc_locked.value.code == 4003
