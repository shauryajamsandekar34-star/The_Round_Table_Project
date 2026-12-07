import hashlib
import hmac
import uuid
from typing import Any, Dict

import httpx


class RazorpaySandboxClient:
    """Razorpay Test/Sandbox checkout and signature verification helper."""

    def __init__(
        self,
        http_client: httpx.AsyncClient,
        key_id: str = "",
        key_secret: str = "",
        webhook_secret: str = "",
        test_mode: bool = True,
    ) -> None:
        self.http_client = http_client
        self.key_id = key_id.strip()
        self.key_secret = key_secret.strip()
        self.webhook_secret = webhook_secret.strip()
        self.test_mode = test_mode

    @property
    def is_live_configured(self) -> bool:
        return bool(self.key_id and self.key_secret)

    async def create_order(
        self,
        amount_paise: int,
        currency: str,
        receipt: str,
        notes: Dict[str, str],
    ) -> Dict[str, Any]:
        """Create a Razorpay order in test mode (or local sandbox if unconfigured)."""
        if self.is_live_configured:
            response = await self.http_client.post(
                "https://api.razorpay.com/v1/orders",
                auth=(self.key_id, self.key_secret),
                json={
                    "amount": amount_paise,
                    "currency": currency,
                    "receipt": receipt,
                    "notes": notes,
                },
                timeout=10.0,
            )
            response.raise_for_status()
            data = response.json()
            return {
                "order_id": data["id"],
                "amount_paise": data["amount"],
                "currency": data["currency"],
                "key_id": self.key_id,
                "sandbox_simulated": False,
            }

        # Safe local sandbox order when Razorpay test credentials are not set
        return {
            "order_id": f"order_sandbox_{uuid.uuid4().hex[:14]}",
            "amount_paise": amount_paise,
            "currency": currency,
            "key_id": "rzp_test_sandbox_local",
            "sandbox_simulated": True,
        }

    def verify_checkout_signature(
        self,
        order_id: str,
        payment_id: str,
        signature: str,
    ) -> bool:
        """Verify Razorpay Checkout payment signature using HMAC-SHA256."""
        if not self.key_secret:
            # Allow local sandbox verification only when order_id is sandbox-prefixed and test_mode is on
            return (
                self.test_mode
                and order_id.startswith("order_sandbox_")
                and signature == f"sandbox_sig_{order_id}_{payment_id}"
            )

        payload = f"{order_id}|{payment_id}".encode("utf-8")
        expected = hmac.new(
            self.key_secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)

    def verify_webhook_signature(
        self,
        raw_body: bytes,
        signature_header: str,
    ) -> bool:
        """Verify X-Razorpay-Signature header against raw request body."""
        if not self.webhook_secret or not signature_header:
            return False
        expected = hmac.new(
            self.webhook_secret.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature_header.strip())
