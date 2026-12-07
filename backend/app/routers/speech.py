import base64
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.config import LANGUAGE_NAMES, SUPPORTED_LANGUAGES, get_settings
from app.db.models import User

router = APIRouter(prefix="/api/speech", tags=["speech"])


class TranscribeAudioRequest(BaseModel):
    audio_base64: str = Field(min_length=16, max_length=3_000_000)
    mime_type: str = Field(default="audio/webm", max_length=64)
    language: str = Field(default="en", max_length=10)


@router.post("/transcribe")
async def transcribe_audio(
    payload: TranscribeAudioRequest,
    request: Request,
    user: User = Depends(get_current_user),
):
    """Server-side speech-to-text fallback for Android APK WebViews and non-Chrome browsers."""
    settings = get_settings()
    if not settings.gemini_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cloud speech transcription fallback is not configured on the server (set GEMINI_API_KEY).",
        )

    lang_code = payload.language if payload.language in SUPPORTED_LANGUAGES else "en"
    lang_name = LANGUAGE_NAMES[lang_code]

    try:
        base64.b64decode(payload.audio_base64, validate=True)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid base64 audio payload.",
        ) from exc

    mime_type = payload.mime_type.split(";")[0].strip() or "audio/webm"
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    prompt = (
        f"Transcribe the spoken {lang_name} audio verbatim into {lang_name} text. "
        "Return ONLY the spoken words. If there is only silence or background noise, return an empty string."
    )

    client = request.app.state.http_client
    response = await client.post(
        url,
        params={"key": settings.gemini_api_key},
        json={
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {
                            "inlineData": {
                                "mimeType": mime_type,
                                "data": payload.audio_base64,
                            }
                        },
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.0,
                "thinkingConfig": {"thinkingBudget": 0},
            },
        },
        timeout=15.0,
    )

    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Speech transcription provider HTTP {response.status_code}",
        )

    data = response.json()
    candidates = data.get("candidates", [])
    parts = (
        candidates[0].get("content", {}).get("parts", [])
        if candidates
        else []
    )
    transcript = str((parts[0] if parts else {}).get("text", "")).strip()
    return {"text": transcript, "language": lang_code}
