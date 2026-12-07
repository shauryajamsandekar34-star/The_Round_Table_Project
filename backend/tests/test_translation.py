import json
import httpx
import pytest

from app.config import Settings
from app.translation.base import TranslationProvider, TranslationProviderError
from app.translation.cache import BoundedTTLCache
from app.translation.providers import (
    AzureTranslatorProvider,
    GeminiTranslateProvider,
    GoogleTranslateProvider,
    MyMemoryTranslateProvider,
    OllamaTranslateProvider,
)
from app.translation.service import TranslationService, build_translation_providers


class FlakyProvider(TranslationProvider):
    name = "flaky"

    def __init__(self, fail_times: int = 1, retryable: bool = True) -> None:
        self.fail_times = fail_times
        self.retryable = retryable
        self.calls = 0

    async def translate(self, text: str, source_language: str, target_language: str) -> str:
        self.calls += 1
        if self.calls <= self.fail_times:
            raise TranslationProviderError("Transient failure", retryable=self.retryable)
        return f"{target_language}:{text}"


def test_bounded_ttl_cache_eviction():
    cache = BoundedTTLCache(max_size=2, ttl_seconds=60)
    cache.set("a", "1")
    cache.set("b", "2")
    cache.get("a")  # Touch 'a' so 'b' becomes LRU
    cache.set("c", "3")
    assert cache.get("a") == "1"
    assert cache.get("b") is None
    assert cache.get("c") == "3"


@pytest.mark.asyncio
async def test_translation_service_caches_and_retries():
    provider = FlakyProvider(fail_times=1, retryable=True)
    service = TranslationService(provider=provider, max_retries=2)

    res1 = await service.translate_one("Hello", "en", "hi")
    assert res1.translated is True
    assert res1.text == "hi:Hello"
    assert provider.calls == 2

    # Second call hits cache
    res2 = await service.translate_one("Hello", "en", "hi")
    assert res2.cached is True
    assert res2.text == "hi:Hello"
    assert provider.calls == 2


@pytest.mark.asyncio
async def test_translation_service_reports_permanent_error_without_mislabeling():
    provider = FlakyProvider(fail_times=5, retryable=False)
    service = TranslationService(provider=provider, max_retries=2)

    res = await service.translate_one("Hello", "en", "hi")
    assert res.translated is False
    assert res.text == "Hello"
    assert res.error is not None


@pytest.mark.asyncio
async def test_azure_multi_target_provider_with_mock_http():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/translate"
        payload = [
            {
                "translations": [
                    {"text": "नमस्ते", "to": "hi"},
                    {"text": "नमस्कार", "to": "mr"},
                ]
            }
        ]
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = AzureTranslatorProvider(
            client=client, api_key="test-key", region="centralindia"
        )
        out = await provider.translate_many("Hello", "en", ["hi", "mr"])
        assert out == {"hi": "नमस्ते", "mr": "नमस्कार"}


@pytest.mark.asyncio
async def test_google_gemini_ollama_providers_with_mock_http():
    def google_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"data": {"translations": [{"translatedText": "नमस्ते"}]}}
        )

    def gemini_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": '"नमस्ते"'}]}}]},
        )

    def ollama_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        assert body["model"] == "translategemma:4b"
        return httpx.Response(200, json={"response": "नमस्ते"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(google_handler)) as c1:
        gp = GoogleTranslateProvider(client=c1, api_key="k")
        assert await gp.translate("Hello", "en", "hi") == "नमस्ते"

    async with httpx.AsyncClient(transport=httpx.MockTransport(gemini_handler)) as c2:
        gem = GeminiTranslateProvider(client=c2, api_key="k")
        assert await gem.translate("Hello", "en", "hi") == "नमस्ते"

    async with httpx.AsyncClient(transport=httpx.MockTransport(ollama_handler)) as c3:
        ol = OllamaTranslateProvider(client=c3)
        assert await ol.translate("Hello", "en", "hi") == "नमस्ते"


@pytest.mark.asyncio
async def test_auto_provider_selects_cloud_and_fails_over_without_ollama():
    settings = Settings(
        translation_provider="auto",
        azure_translator_key="az-key",
        gemini_api_key="gem-key",
        mymemory_enabled=True,
    )
    async with httpx.AsyncClient() as client:
        providers = build_translation_providers(settings, client)
    assert [p.name for p in providers] == ["azure", "gemini", "mymemory"]

    primary = FlakyProvider(fail_times=5, retryable=False)
    backup = FlakyProvider(fail_times=0, retryable=False)
    backup.name = "backup"
    service = TranslationService(
        provider=primary,
        fallback_providers=[backup],
        max_retries=0,
    )
    res = await service.translate_one("Hello", "en", "hi")
    assert res.translated is True
    assert res.provider == "backup"
    assert res.text == "hi:Hello"


@pytest.mark.asyncio
async def test_auto_provider_defaults_to_zero_cost_mymemory_when_no_keys_set():
    settings = Settings(translation_provider="auto")
    async with httpx.AsyncClient() as client:
        providers = build_translation_providers(settings, client)
    assert [p.name for p in providers] == ["mymemory"]


@pytest.mark.asyncio
async def test_mymemory_provider_with_mock_http():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.mymemory.translated.net"
        return httpx.Response(
            200,
            json={
                "responseStatus": 200,
                "responseData": {"translatedText": "नमस्ते"},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        mm = MyMemoryTranslateProvider(client=client, email="dev@roundtable.test")
        assert await mm.translate("Hello", "en", "hi") == "नमस्ते"


@pytest.mark.asyncio
async def test_auto_provider_without_keys_and_mymemory_disabled_reports_unconfigured():
    settings = Settings(translation_provider="auto", mymemory_enabled=False)
    async with httpx.AsyncClient() as client:
        providers = build_translation_providers(settings, client)
    assert providers[0].name == "unconfigured"
