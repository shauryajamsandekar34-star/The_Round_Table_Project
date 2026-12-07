import hashlib
import hmac
import json


def test_sandbox_checkout_upgrade_and_webhook_verification(client):
    headers = {"Authorization": "Bearer token-host"}

    # Check plans endpoint
    plans_res = client.get("/api/billing/plans")
    assert plans_res.status_code == 200
    assert len(plans_res.json()["plans"]) == 3

    # Start sandbox checkout for Pro
    checkout = client.post(
        "/api/billing/checkout",
        headers=headers,
        json={"plan_code": "pro"},
    )
    assert checkout.status_code == 200
    order = checkout.json()
    assert order["sandbox_simulated"] is True

    # Invalid signature must fail
    bad_verify = client.post(
        "/api/billing/verify",
        headers=headers,
        json={
            "plan_code": "pro",
            "order_id": order["order_id"],
            "payment_id": "pay_123",
            "signature": "wrong_signature",
        },
    )
    assert bad_verify.status_code == 400

    # Valid sandbox signature upgrades plan to pro
    payment_id = "pay_sandbox_001"
    good_verify = client.post(
        "/api/billing/verify",
        headers=headers,
        json={
            "plan_code": "pro",
            "order_id": order["order_id"],
            "payment_id": payment_id,
            "signature": f"sandbox_sig_{order['order_id']}_{payment_id}",
        },
    )
    assert good_verify.status_code == 200
    assert good_verify.json()["plan_code"] == "pro"

    # Pro user can now create a room with transcript saving enabled!
    room_res = client.post(
        "/api/rooms",
        headers=headers,
        json={"title": "Pro Transcript Room", "save_transcripts": True},
    )
    assert room_res.status_code == 201
    assert room_res.json()["save_transcripts"] is True

    # Cancel subscription at period end
    cancel_res = client.post("/api/billing/cancel", headers=headers)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["cancel_at_period_end"] is True

    # Webhook signature verification
    webhook_payload = json.dumps(
        {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_wh_999",
                        "amount": 49900,
                        "currency": "INR",
                        "notes": {"plan_code": "pro"},
                    }
                }
            },
        }
    ).encode("utf-8")

    bad_wh = client.post(
        "/api/webhooks/razorpay",
        content=webhook_payload,
        headers={"X-Razorpay-Signature": "bad"},
    )
    assert bad_wh.status_code == 400

    good_sig = hmac.new(
        b"test_webhook_secret", webhook_payload, hashlib.sha256
    ).hexdigest()
    good_wh = client.post(
        "/api/webhooks/razorpay",
        content=webhook_payload,
        headers={"X-Razorpay-Signature": good_sig},
    )
    assert good_wh.status_code == 200
    assert good_wh.json()["received"] is True
