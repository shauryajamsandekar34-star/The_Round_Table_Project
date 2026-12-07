def test_unauthenticated_requests_are_rejected(client):
    res = client.get("/api/auth/me")
    assert res.status_code == 401

    res_bad = client.get(
        "/api/auth/me", headers={"Authorization": "Bearer invalid-token"}
    )
    assert res_bad.status_code == 401


def test_authenticated_profile_lifecycle(client):
    headers = {"Authorization": "Bearer token-host"}
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    body = me.json()
    assert body["email"] == "host@roundtable.test"
    assert body["subscription"]["plan_code"] == "free"

    patch = client.patch(
        "/api/auth/profile",
        headers=headers,
        json={
            "display_name": "Shitanshu",
            "preferred_speak_lang": "hi",
            "preferred_caption_lang": "mr",
        },
    )
    assert patch.status_code == 200
    assert patch.json()["display_name"] == "Shitanshu"
    assert patch.json()["preferred_caption_lang"] == "mr"

    bad_lang = client.patch(
        "/api/auth/profile",
        headers=headers,
        json={"preferred_caption_lang": "xx"},
    )
    assert bad_lang.status_code == 400
