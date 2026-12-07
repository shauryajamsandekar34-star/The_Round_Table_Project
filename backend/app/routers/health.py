from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Request

from app.auth.dependencies import get_optional_user
from app.config import SUPPORTED_LANGUAGES, get_settings
from app.db.models import User

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(request: Request):
    settings = get_settings()
    room_manager = request.app.state.room_manager
    translation_service = request.app.state.translation_service
    return {
        "status": "ok",
        "environment": settings.app_env,
        "translation_provider": translation_service.provider.name,
        "redis_enabled": room_manager.redis_enabled,
        "active_rooms": room_manager.active_room_count(),
    }


@router.get("/api/languages")
async def list_languages():
    return {
        "languages": [
            {"code": code, **meta} for code, meta in SUPPORTED_LANGUAGES.items()
        ]
    }


@router.get("/translation-status")
async def translation_status(request: Request):
    translation_service = request.app.state.translation_service
    provider_info = await translation_service.provider.health_check()
    return {
        **provider_info,
        "fallback_providers": [p.name for p in translation_service.fallback_providers],
        "last_error": translation_service.last_error,
        "cache_entries": len(translation_service.cache),
    }


@router.get("/test-translation")
async def test_translation(
    request: Request,
    text: str = "नमस्ते, आप कैसे हैं?",
    source: str = "hi",
    target: str = "en",
    user: User | None = Depends(get_optional_user),
):
    settings = get_settings()
    if settings.is_production and user is None:
        from fastapi import HTTPException, status

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required in production.",
        )

    translation_service = request.app.state.translation_service
    result = await translation_service.translate_one(
        text=text,
        source_language=source,
        target_language=target,
    )
    return {
        "source": text,
        "source_language": source,
        "target_language": target,
        "translation": result.text,
        "translated": result.translated,
        "provider": result.provider,
        "cached": result.cached,
        "error": result.error,
    }


@router.get("/ollama")
async def ollama_status(request: Request):
    settings = get_settings()
    parsed = urlparse(settings.ollama_url)
    tags_url = (
        f"{parsed.scheme}://{parsed.netloc}/api/tags"
        if parsed.scheme and parsed.netloc
        else "http://127.0.0.1:11434/api/tags"
    )
    client = request.app.state.http_client
    try:
        response = await client.get(tags_url, timeout=5.0)
        if response.status_code != 200:
            return {"connected": False, "error": f"HTTP {response.status_code}"}
        data = response.json()
        models = [m.get("name") for m in data.get("models", [])]
        return {
            "connected": True,
            "models": models,
            "selected_model": settings.ollama_model,
        }
    except Exception as exc:
        return {"connected": False, "error": str(exc)}
