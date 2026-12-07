import asyncio
import logging
import random
from typing import Dict, Iterable, List, Optional

import httpx

from app.config import Settings
from .base import (
    TranslationProvider,
    TranslationProviderError,
    TranslationResult,
)
from .cache import BoundedTTLCache
from .providers import (
    AzureTranslatorProvider,
    GeminiTranslateProvider,
    GoogleTranslateProvider,
    MyMemoryTranslateProvider,
    OllamaTranslateProvider,
)

logger = logging.getLogger(__name__)


class UnconfiguredCloudProvider(TranslationProvider):
    """Returned when TRANSLATION_PROVIDER=auto has no cloud API keys configured."""

    name = "unconfigured"

    async def translate(
        self,
        text: str,
        source_language: str,
        target_language: str,
    ) -> str:
        raise TranslationProviderError(
            "No cloud translation API key is configured on the server. Set AZURE_TRANSLATOR_KEY, GOOGLE_TRANSLATE_API_KEY, or GEMINI_API_KEY.",
            retryable=False,
        )

    async def health_check(self) -> Dict[str, object]:
        return {
            "provider": self.name,
            "configured": False,
            "message": "Set AZURE_TRANSLATOR_KEY, GOOGLE_TRANSLATE_API_KEY, or GEMINI_API_KEY on the backend.",
        }


def build_translation_providers(
    settings: Settings,
    client: httpx.AsyncClient,
) -> List[TranslationProvider]:
    """Build ordered primary + failover translation providers.

    When TRANSLATION_PROVIDER=auto (default), selects configured cloud providers
    (Azure -> Google -> Gemini) so mobile APK/web clients never require Ollama.
    """
    requested = settings.translation_provider.strip().lower()
    timeout = settings.translation_timeout_seconds

    if requested == "ollama":
        return [
            OllamaTranslateProvider(
                client=client,
                url=settings.ollama_url,
                model=settings.ollama_model,
                token=settings.ollama_token,
                timeout=max(timeout, 30.0),
            )
        ]

    available_cloud: Dict[str, TranslationProvider] = {}
    if settings.azure_translator_key:
        available_cloud["azure"] = AzureTranslatorProvider(
            client=client,
            api_key=settings.azure_translator_key,
            region=settings.azure_translator_region,
            endpoint=settings.azure_translator_endpoint,
            timeout=timeout,
        )
    if settings.google_translate_api_key:
        available_cloud["google"] = GoogleTranslateProvider(
            client=client,
            api_key=settings.google_translate_api_key,
            timeout=timeout,
        )
    if settings.gemini_api_key:
        available_cloud["gemini"] = GeminiTranslateProvider(
            client=client,
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            timeout=max(timeout, 10.0),
        )
    if settings.mymemory_enabled:
        available_cloud["mymemory"] = MyMemoryTranslateProvider(
            client=client,
            email=settings.mymemory_email,
            timeout=timeout,
        )

    if requested in ("azure", "google", "gemini", "mymemory"):
        if requested in available_cloud:
            ordered = [available_cloud[requested]]
            for name, provider in available_cloud.items():
                if name != requested:
                    ordered.append(provider)
            return ordered

        # Explicit provider selected without a key yet; construct it so diagnostics show which key is missing
        if requested == "azure":
            return [
                AzureTranslatorProvider(
                    client=client,
                    api_key=settings.azure_translator_key,
                    region=settings.azure_translator_region,
                    endpoint=settings.azure_translator_endpoint,
                    timeout=timeout,
                )
            ]
        if requested == "google":
            return [
                GoogleTranslateProvider(
                    client=client,
                    api_key=settings.google_translate_api_key,
                    timeout=timeout,
                )
            ]
        if requested == "mymemory":
            return [
                MyMemoryTranslateProvider(
                    client=client,
                    email=settings.mymemory_email,
                    timeout=timeout,
                )
            ]
        return [
            GeminiTranslateProvider(
                client=client,
                api_key=settings.gemini_api_key,
                model=settings.gemini_model,
                timeout=max(timeout, 10.0),
            )
        ]

    # 'auto' mode: return all configured cloud providers in priority order
    if available_cloud:
        return [
            available_cloud[name]
            for name in ("azure", "google", "gemini", "mymemory")
            if name in available_cloud
        ]

    return [UnconfiguredCloudProvider()]


def build_translation_provider(
    settings: Settings,
    client: httpx.AsyncClient,
) -> TranslationProvider:
    """Return the primary configured translation provider."""
    return build_translation_providers(settings, client)[0]


class TranslationService:
    """Coordinates caching, singleflight deduplication, retries, failover, and batching."""

    def __init__(
        self,
        provider: TranslationProvider,
        fallback_providers: Optional[List[TranslationProvider]] = None,
        cache: Optional[BoundedTTLCache] = None,
        max_retries: int = 2,
    ) -> None:
        self.provider = provider
        self.fallback_providers: List[TranslationProvider] = fallback_providers or []
        self.cache = cache or BoundedTTLCache()
        self.max_retries = max_retries
        self.last_error: Optional[str] = None
        self._inflight: Dict[str, asyncio.Future[tuple[str, str]]] = {}

    @staticmethod
    def _cache_key(source_language: str, target_language: str, text: str) -> str:
        return f"{source_language}:{target_language}:{text.strip().lower()}"

    async def _run_with_retries(self, coro_factory):
        attempt = 0
        while True:
            try:
                return await coro_factory()
            except TranslationProviderError as exc:
                if not exc.retryable or attempt >= self.max_retries:
                    raise
                delay = (0.25 * (2**attempt)) + random.uniform(0.0, 0.15)
                attempt += 1
                await asyncio.sleep(delay)

    def _provider_chain(self) -> List[TranslationProvider]:
        return [self.provider, *self.fallback_providers]

    async def translate_one(
        self,
        text: str,
        source_language: str,
        target_language: str,
    ) -> TranslationResult:
        """Translate a single text with cache, singleflight deduplication, and failover."""
        cleaned = text.strip()
        if not cleaned or source_language == target_language:
            return TranslationResult(
                text=cleaned,
                translated=False,
                provider=self.provider.name,
            )

        key = self._cache_key(source_language, target_language, cleaned)
        cached_value = self.cache.get(key)
        if cached_value is not None:
            return TranslationResult(
                text=cached_value,
                translated=True,
                provider=self.provider.name,
                cached=True,
            )

        inflight = self._inflight.get(key)
        if inflight is not None:
            try:
                translated_text, used_provider = await inflight
                return TranslationResult(
                    text=translated_text,
                    translated=True,
                    provider=used_provider,
                    cached=True,
                )
            except Exception as exc:
                return TranslationResult(
                    text=cleaned,
                    translated=False,
                    provider=self.provider.name,
                    error=str(exc),
                )

        loop = asyncio.get_running_loop()
        future: asyncio.Future[tuple[str, str]] = loop.create_future()
        self._inflight[key] = future

        last_exc: Optional[Exception] = None
        try:
            for active_provider in self._provider_chain():
                try:
                    translated_text = await self._run_with_retries(
                        lambda p=active_provider: p.translate(
                            text=cleaned,
                            source_language=source_language,
                            target_language=target_language,
                        )
                    )
                    self.cache.set(key, translated_text)
                    self.last_error = None
                    if not future.done():
                        future.set_result((translated_text, active_provider.name))
                    return TranslationResult(
                        text=translated_text,
                        translated=True,
                        provider=active_provider.name,
                    )
                except Exception as exc:
                    last_exc = exc
                    logger.warning(
                        "Provider %s failed (%s -> %s): %s",
                        active_provider.name,
                        source_language,
                        target_language,
                        exc,
                    )

            err_msg = str(last_exc) if last_exc else "Translation failed"
            self.last_error = err_msg
            if not future.done() and last_exc is not None:
                future.set_exception(last_exc)
            return TranslationResult(
                text=cleaned,
                translated=False,
                provider=self.provider.name,
                error=err_msg,
            )
        finally:
            self._inflight.pop(key, None)

    async def translate_batch(
        self,
        text: str,
        source_language: str,
        target_languages: Iterable[str],
    ) -> Dict[str, TranslationResult]:
        """Translate one utterance to all unique target languages with cloud failover."""
        cleaned = text.strip()
        unique_targets = list(dict.fromkeys(target_languages))
        results: Dict[str, TranslationResult] = {}
        uncached_targets = []

        for target in unique_targets:
            if not cleaned or target == source_language:
                results[target] = TranslationResult(
                    text=cleaned,
                    translated=False,
                    provider=self.provider.name,
                )
                continue

            key = self._cache_key(source_language, target, cleaned)
            cached = self.cache.get(key)
            if cached is not None:
                results[target] = TranslationResult(
                    text=cached,
                    translated=True,
                    provider=self.provider.name,
                    cached=True,
                )
            else:
                uncached_targets.append(target)

        if not uncached_targets:
            return results

        last_exc: Optional[Exception] = None
        for active_provider in self._provider_chain():
            try:
                translated_map = await self._run_with_retries(
                    lambda p=active_provider: p.translate_many(
                        text=cleaned,
                        source_language=source_language,
                        target_languages=uncached_targets,
                    )
                )
                self.last_error = None
                for target in uncached_targets:
                    translated_text = translated_map.get(target, "").strip()
                    if translated_text:
                        self.cache.set(
                            self._cache_key(source_language, target, cleaned),
                            translated_text,
                        )
                        results[target] = TranslationResult(
                            text=translated_text,
                            translated=True,
                            provider=active_provider.name,
                        )
                    else:
                        results[target] = TranslationResult(
                            text=cleaned,
                            translated=False,
                            provider=active_provider.name,
                            error="Empty translation output",
                        )
                return results
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "Batch provider %s failed (%s -> %s): %s",
                    active_provider.name,
                    source_language,
                    uncached_targets,
                    exc,
                )

        err_msg = str(last_exc) if last_exc else "Translation failed"
        self.last_error = err_msg
        for target in uncached_targets:
            results[target] = TranslationResult(
                text=cleaned,
                translated=False,
                provider=self.provider.name,
                error=err_msg,
            )
        return results
