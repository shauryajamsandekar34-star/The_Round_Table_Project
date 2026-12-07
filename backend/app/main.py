from collections import defaultdict, deque
from contextlib import asynccontextmanager
import logging
import time
from typing import Deque, Dict

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import httpx

from app.auth.firebase import FirebaseTokenVerifier
from app.billing.razorpay_client import RazorpaySandboxClient
from app.config import Settings, get_settings
from app.db.base import Base, create_engine_and_sessionmaker
from app.logging_config import setup_logging
from app.realtime.state import RoomManager
from app.realtime.ws import router as ws_router
from app.routers import auth, billing, health, rooms, speech
from app.translation.cache import BoundedTTLCache
from app.translation.service import TranslationService, build_translation_providers

logger = logging.getLogger(__name__)


def create_app(
    settings_override: Settings | None = None,
    token_verifier_override: FirebaseTokenVerifier | None = None,
) -> FastAPI:
    """Create and configure the Roundtable FastAPI application."""
    settings = settings_override or get_settings()
    setup_logging(settings.log_level)

    rate_buckets: Dict[str, Deque[float]] = defaultdict(deque)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine, session_factory = create_engine_and_sessionmaker(
            settings.database_url
        )
        # Ensure schema exists for local SQLite/dev quickstart; production uses Alembic
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        http_client = httpx.AsyncClient(
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=20)
        )
        providers = build_translation_providers(settings, http_client)
        provider = providers[0]
        translation_service = TranslationService(
            provider=provider,
            fallback_providers=providers[1:],
            cache=BoundedTTLCache(
                max_size=settings.translation_cache_max_size,
                ttl_seconds=settings.translation_cache_ttl_seconds,
            ),
        )
        room_manager = RoomManager(redis_url=settings.redis_url)
        await room_manager.startup()

        token_verifier = token_verifier_override or FirebaseTokenVerifier(
            project_id=settings.firebase_project_id,
            credentials_path=settings.firebase_credentials_path,
            http_client=http_client,
        )
        razorpay_client = RazorpaySandboxClient(
            http_client=http_client,
            key_id=settings.razorpay_key_id,
            key_secret=settings.razorpay_key_secret,
            webhook_secret=settings.razorpay_webhook_secret,
            test_mode=settings.razorpay_test_mode,
        )

        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.http_client = http_client
        app.state.translation_service = translation_service
        app.state.room_manager = room_manager
        app.state.token_verifier = token_verifier
        app.state.razorpay_client = razorpay_client

        logger.info(
            "Roundtable backend started (env=%s, provider=%s, redis=%s)",
            settings.app_env,
            provider.name,
            room_manager.redis_enabled,
        )
        try:
            yield
        finally:
            await room_manager.shutdown()
            await http_client.aclose()
            await engine.dispose()

    app = FastAPI(title="Roundtable API", version="2.0.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Razorpay-Signature"],
    )

    @app.middleware("http")
    async def rate_limit_middleware(request: Request, call_next):
        if request.url.path == "/health":
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        bucket = rate_buckets[client_ip]
        while bucket and now - bucket[0] > 60.0:
            bucket.popleft()

        if len(bucket) >= settings.rate_limit_requests_per_minute:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please slow down."},
            )
        bucket.append(now)
        return await call_next(request)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(rooms.router)
    app.include_router(billing.router)
    app.include_router(speech.router)
    app.include_router(ws_router)

    return app


app = create_app()
