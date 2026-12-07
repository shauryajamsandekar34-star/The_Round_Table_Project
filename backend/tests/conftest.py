from typing import Dict
from fastapi.testclient import TestClient
import pytest

from app.auth.firebase import FirebaseClaims, InvalidAuthTokenError
from app.config import Settings
from app.main import create_app
from app.translation.base import TranslationProvider


class FakeTokenVerifier:
    """In-memory Firebase token verifier for automated tests."""

    USERS: Dict[str, FirebaseClaims] = {
        "token-host": FirebaseClaims(
            uid="uid-host",
            email="host@roundtable.test",
            name="Host User",
            email_verified=True,
        ),
        "token-guest": FirebaseClaims(
            uid="uid-guest",
            email="guest@roundtable.test",
            name="Guest User",
            email_verified=True,
        ),
        "token-extra": FirebaseClaims(
            uid="uid-extra",
            email="extra@roundtable.test",
            name="Extra User",
            email_verified=True,
        ),
    }

    async def verify(self, token: str) -> FirebaseClaims:
        claims = self.USERS.get(token.strip())
        if not claims:
            raise InvalidAuthTokenError("Invalid test token.")
        return claims


class MockTranslationProvider(TranslationProvider):
    name = "mock"

    def __init__(self) -> None:
        self.calls = 0

    async def translate(
        self, text: str, source_language: str, target_language: str
    ) -> str:
        self.calls += 1
        return f"[{target_language}] {text}"


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_roundtable.db"
    settings = Settings(
        app_env="development",
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        translation_provider="ollama",
        razorpay_test_mode=True,
        razorpay_webhook_secret="test_webhook_secret",
        rate_limit_requests_per_minute=1000,
    )
    app = create_app(
        settings_override=settings,
        token_verifier_override=FakeTokenVerifier(),
    )
    with TestClient(app) as test_client:
        mock_provider = MockTranslationProvider()
        app.state.translation_service.provider = mock_provider
        app.state.translation_service.fallback_providers = []
        app.state.mock_provider = mock_provider
        yield test_client
