from dataclasses import dataclass
import logging
import os
import re
import time
from typing import Dict, Optional

from cryptography.x509 import load_pem_x509_certificate
import httpx
import jwt

logger = logging.getLogger(__name__)

GOOGLE_CERTS_URL = (
    "https://www.googleapis.com/robot/v1/metadata/x509/"
    "securetoken@system.gserviceaccount.com"
)


class InvalidAuthTokenError(Exception):
    """Raised when a Firebase ID token is missing, expired, or invalid."""


@dataclass(slots=True)
class FirebaseClaims:
    uid: str
    email: str
    name: str
    email_verified: bool


class FirebaseTokenVerifier:
    """Verifies Firebase ID tokens via Admin SDK or Google's public x509 certs."""

    def __init__(
        self,
        project_id: str,
        credentials_path: str = "",
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self.project_id = project_id.strip()
        self.credentials_path = credentials_path.strip()
        self._http_client = http_client
        self._firebase_app = None
        self._certs_cache: Dict[str, str] = {}
        self._certs_expires_at: float = 0.0

        if self.credentials_path and os.path.exists(self.credentials_path):
            try:
                import firebase_admin
                from firebase_admin import credentials

                if not firebase_admin._apps:
                    cred = credentials.Certificate(self.credentials_path)
                    self._firebase_app = firebase_admin.initialize_app(cred)
                else:
                    self._firebase_app = firebase_admin.get_app()
                logger.info("Initialized Firebase Admin SDK using service account.")
            except Exception as exc:
                logger.warning(
                    "Could not initialize Firebase Admin SDK (%s); falling back to public JWKS verification.",
                    exc,
                )

    async def _get_google_certs(self) -> Dict[str, str]:
        now = time.monotonic()
        if self._certs_cache and now < self._certs_expires_at:
            return self._certs_cache

        client = self._http_client or httpx.AsyncClient(timeout=5.0)
        close_after = self._http_client is None
        try:
            response = await client.get(GOOGLE_CERTS_URL)
            if response.status_code != 200:
                raise InvalidAuthTokenError(
                    "Could not fetch Firebase public certificates."
                )
            certs = response.json()
            max_age = 3600
            cache_control = response.headers.get("cache-control", "")
            match = re.search(r"max-age=(\d+)", cache_control)
            if match:
                max_age = max(60, int(match.group(1)))
            self._certs_cache = certs
            self._certs_expires_at = now + max_age
            return certs
        finally:
            if close_after:
                await client.aclose()

    async def verify(self, token: str) -> FirebaseClaims:
        """Verify a Firebase ID token and return normalized claims."""
        raw_token = token.strip()
        if not raw_token:
            raise InvalidAuthTokenError("Authentication token is required.")

        if self._firebase_app is not None:
            try:
                from firebase_admin import auth as fb_auth

                decoded = fb_auth.verify_id_token(raw_token, app=self._firebase_app)
                return self._claims_from_dict(decoded)
            except Exception as exc:
                raise InvalidAuthTokenError("Invalid or expired Firebase token.") from exc

        if not self.project_id:
            raise InvalidAuthTokenError(
                "FIREBASE_PROJECT_ID is not configured on the server."
            )

        try:
            header = jwt.get_unverified_header(raw_token)
            kid = header.get("kid")
            if not kid:
                raise InvalidAuthTokenError("Token header is missing key ID.")

            certs = await self._get_google_certs()
            pem = certs.get(kid)
            if not pem:
                # Force refresh once in case keys rotated
                self._certs_expires_at = 0.0
                certs = await self._get_google_certs()
                pem = certs.get(kid)
            if not pem:
                raise InvalidAuthTokenError("Unknown Firebase signing key.")

            cert = load_pem_x509_certificate(pem.encode("utf-8"))
            public_key = cert.public_key()

            decoded = jwt.decode(
                raw_token,
                key=public_key,
                algorithms=["RS256"],
                audience=self.project_id,
                issuer=f"https://securetoken.google.com/{self.project_id}",
            )
            return self._claims_from_dict(decoded)
        except InvalidAuthTokenError:
            raise
        except jwt.PyJWTError as exc:
            raise InvalidAuthTokenError(f"Invalid authentication token: {exc}") from exc

    @staticmethod
    def _claims_from_dict(decoded: dict) -> FirebaseClaims:
        uid = str(decoded.get("sub") or decoded.get("user_id") or "").strip()
        if not uid:
            raise InvalidAuthTokenError("Token missing subject UID.")
        email = str(decoded.get("email") or f"{uid}@users.roundtable.local").strip().lower()
        name = str(decoded.get("name") or email.split("@")[0]).strip()[:80]
        email_verified = bool(decoded.get("email_verified", False))
        return FirebaseClaims(
            uid=uid,
            email=email,
            name=name,
            email_verified=email_verified,
        )
