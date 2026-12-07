from functools import lru_cache
from typing import Dict, List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


SUPPORTED_LANGUAGES: Dict[str, Dict[str, str]] = {
    "en": {"name": "English", "speech": "en-IN", "native": "English"},
    "hi": {"name": "Hindi", "speech": "hi-IN", "native": "हिन्दी"},
    "mr": {"name": "Marathi", "speech": "mr-IN", "native": "मराठी"},
    "ta": {"name": "Tamil", "speech": "ta-IN", "native": "தமிழ்"},
    "te": {"name": "Telugu", "speech": "te-IN", "native": "తెలుగు"},
    "kn": {"name": "Kannada", "speech": "kn-IN", "native": "ಕನ್ನಡ"},
    "gu": {"name": "Gujarati", "speech": "gu-IN", "native": "ગુજરાતી"},
    "bn": {"name": "Bengali", "speech": "bn-IN", "native": "বাংলা"},
}

LANGUAGE_NAMES: Dict[str, str] = {
    code: meta["name"] for code, meta in SUPPORTED_LANGUAGES.items()
}


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development")
    app_name: str = Field(default="Roundtable")
    app_host: str = Field(default="0.0.0.0")
    app_port: int = Field(default=8000)
    log_level: str = Field(default="INFO")

    # CORS (includes Capacitor/APK localhost origins alongside web dev)
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,capacitor://localhost,http://localhost,https://localhost"
    )

    # Database & Redis
    database_url: str = Field(default="sqlite+aiosqlite:///./roundtable.db")
    redis_url: str = Field(default="")

    # Translation Engine: auto | azure | google | gemini | ollama
    # 'auto' selects configured cloud providers (Azure -> Google -> Gemini) with no Ollama dependency.
    translation_provider: str = Field(default="auto")
    translation_timeout_seconds: float = Field(default=8.0)
    translation_cache_max_size: int = Field(default=5000)
    translation_cache_ttl_seconds: int = Field(default=3600)

    # Microsoft Azure AI Translator
    azure_translator_key: str = Field(default="")
    azure_translator_region: str = Field(default="centralindia")
    azure_translator_endpoint: str = Field(
        default="https://api.cognitive.microsofttranslator.com"
    )

    # Google Cloud Translation
    google_translate_api_key: str = Field(default="")
    google_cloud_project_id: str = Field(default="")

    # Google Gemini API (Free tier available via Google AI Studio; no card required)
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-2.5-flash-lite")

    # MyMemory Public Free API (0-cost fallback, no card/key required; email boosts limit to 50k chars/day)
    mymemory_enabled: bool = Field(default=True)
    mymemory_email: str = Field(default="")

    # Optional legacy Ollama (only used when TRANSLATION_PROVIDER=ollama explicitly)
    ollama_url: str = Field(default="http://127.0.0.1:11434/api/generate")
    ollama_token: str = Field(default="")
    ollama_model: str = Field(default="translategemma:4b")

    # Firebase Auth
    firebase_credentials_path: str = Field(default="")
    firebase_project_id: str = Field(default="roundtable-78095")

    # Razorpay (Test / Sandbox)
    razorpay_test_mode: bool = Field(default=True)
    razorpay_key_id: str = Field(default="")
    razorpay_key_secret: str = Field(default="")
    razorpay_webhook_secret: str = Field(default="")

    # Security / Rate Limiting
    rate_limit_requests_per_minute: int = Field(default=120)
    ws_max_message_bytes: int = Field(default=4096)

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() == "production"

    @property
    def cors_origin_list(self) -> List[str]:
        origins = [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]
        if self.is_production:
            return [o for o in origins if o != "*"]
        return origins or ["http://localhost:5173"]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
