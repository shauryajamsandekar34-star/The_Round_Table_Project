import asyncio
import html
from typing import Dict, Iterable, List
import httpx

from app.config import LANGUAGE_NAMES
from .base import TranslationProvider, TranslationProviderError


def _split_utf8_chunks(text: str, max_bytes: int = 450) -> List[str]:
    """Split text into chunks safely below MyMemory's 500-byte UTF-8 segment limit."""
    words = text.split()
    if not words:
        return []
    chunks: List[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip() if current else word
        if len(candidate.encode("utf-8")) <= max_bytes:
            current = candidate
        else:
            if current:
                chunks.append(current)
            # Handle single extraordinarily long token
            if len(word.encode("utf-8")) > max_bytes:
                encoded = word.encode("utf-8")[:max_bytes]
                chunks.append(encoded.decode("utf-8", errors="ignore"))
                current = ""
            else:
                current = word
    if current:
        chunks.append(current)
    return chunks


def _strip_surrounding_quotes(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) >= 2 and cleaned[0] == '"' and cleaned[-1] == '"':
        return cleaned[1:-1].strip()
    return cleaned


class AzureTranslatorProvider(TranslationProvider):
    """Microsoft Azure AI Translator v3 provider with multi-target batching."""

    name = "azure"

    def __init__(
        self,
        client: httpx.AsyncClient,
        api_key: str,
        region: str,
        endpoint: str = "https://api.cognitive.microsofttranslator.com",
        timeout: float = 8.0,
    ) -> None:
        self.client = client
        self.api_key = api_key
        self.region = region
        self.endpoint = endpoint.rstrip("/")
        self.timeout = timeout

    def _ensure_configured(self) -> None:
        if not self.api_key:
            raise TranslationProviderError(
                "AZURE_TRANSLATOR_KEY is not configured.",
                retryable=False,
            )

    async def translate(
        self,
        text: str,
        source_language: str,
        target_language: str,
    ) -> str:
        results = await self.translate_many(
            text=text,
            source_language=source_language,
            target_languages=[target_language],
        )
        return results[target_language]

    async def translate_many(
        self,
        text: str,
        source_language: str,
        target_languages: Iterable[str],
    ) -> Dict[str, str]:
        self._ensure_configured()
        targets: List[str] = list(dict.fromkeys(target_languages))
        if not targets:
            return {}

        params: List[tuple[str, str]] = [
            ("api-version", "3.0"),
            ("from", source_language),
        ]
        for target in targets:
            params.append(("to", target))

        headers = {
            "Ocp-Apim-Subscription-Key": self.api_key,
            "Ocp-Apim-Subscription-Region": self.region,
            "Content-Type": "application/json",
        }

        try:
            response = await self.client.post(
                f"{self.endpoint}/translate",
                params=params,
                headers=headers,
                json=[{"Text": text}],
                timeout=self.timeout,
            )
        except httpx.TimeoutException as exc:
            raise TranslationProviderError(
                f"Azure Translator timed out: {exc}",
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise TranslationProviderError(
                f"Azure Translator network error: {exc}",
                retryable=True,
            ) from exc

        if response.status_code in (429, 500, 502, 503, 504):
            raise TranslationProviderError(
                f"Azure Translator temporary HTTP {response.status_code}",
                retryable=True,
            )
        if response.status_code != 200:
            raise TranslationProviderError(
                f"Azure Translator HTTP {response.status_code}",
                retryable=False,
            )

        payload = response.json()
        translations = (payload[0] if payload else {}).get("translations", [])
        mapped: Dict[str, str] = {}
        for item in translations:
            lang = item.get("to")
            translated_text = str(item.get("text", "")).strip()
            if lang and translated_text:
                mapped[lang] = translated_text

        for target in targets:
            if target not in mapped:
                raise TranslationProviderError(
                    f"Azure Translator missing output for {target}",
                    retryable=False,
                )
        return mapped

    async def health_check(self) -> Dict[str, object]:
        return {
            "provider": self.name,
            "configured": bool(self.api_key),
            "region": self.region,
        }


class GoogleTranslateProvider(TranslationProvider):
    """Google Cloud Translation v2 REST provider."""

    name = "google"

    def __init__(
        self,
        client: httpx.AsyncClient,
        api_key: str,
        timeout: float = 8.0,
    ) -> None:
        self.client = client
        self.api_key = api_key
        self.timeout = timeout

    async def translate(
        self,
        text: str,
        source_language: str,
        target_language: str,
    ) -> str:
        if not self.api_key:
            raise TranslationProviderError(
                "GOOGLE_TRANSLATE_API_KEY is not configured.",
                retryable=False,
            )

        try:
            response = await self.client.post(
                "https://translation.googleapis.com/language/translate/v2",
                params={"key": self.api_key},
                json={
                    "q": text,
                    "source": source_language,
                    "target": target_language,
                    "format": "text",
                },
                timeout=self.timeout,
            )
        except httpx.TimeoutException as exc:
            raise TranslationProviderError(
                f"Google Translate timed out: {exc}",
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise TranslationProviderError(
                f"Google Translate network error: {exc}",
                retryable=True,
            ) from exc

        if response.status_code in (429, 500, 502, 503, 504):
            raise TranslationProviderError(
                f"Google Translate temporary HTTP {response.status_code}",
                retryable=True,
            )
        if response.status_code != 200:
            raise TranslationProviderError(
                f"Google Translate HTTP {response.status_code}",
                retryable=False,
            )

        data = response.json()
        translations = data.get("data", {}).get("translations", [])
        translated = str(
            (translations[0] if translations else {}).get("translatedText", "")
        ).strip()
        if not translated:
            raise TranslationProviderError(
                "Google Translate returned empty text",
                retryable=False,
            )
        return translated

    async def translate_many(
        self,
        text: str,
        source_language: str,
        target_languages: Iterable[str],
    ) -> Dict[str, str]:
        targets = list(dict.fromkeys(target_languages))
        tasks = [
            self.translate(text, source_language, target) for target in targets
        ]
        results = await asyncio.gather(*tasks)
        return dict(zip(targets, results))

    async def health_check(self) -> Dict[str, object]:
        return {
            "provider": self.name,
            "configured": bool(self.api_key),
        }


class GeminiTranslateProvider(TranslationProvider):
    """Google Gemini API translation provider optimized for low latency."""

    name = "gemini"

    def __init__(
        self,
        client: httpx.AsyncClient,
        api_key: str,
        model: str = "gemini-2.5-flash-lite",
        timeout: float = 10.0,
    ) -> None:
        self.client = client
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    async def translate(
        self,
        text: str,
        source_language: str,
        target_language: str,
    ) -> str:
        if not self.api_key:
            raise TranslationProviderError(
                "GEMINI_API_KEY is not configured.",
                retryable=False,
            )

        source_name = LANGUAGE_NAMES.get(source_language, source_language)
        target_name = LANGUAGE_NAMES.get(target_language, target_language)

        prompt = (
            f"Translate this spoken conversation caption from {source_name} "
            f"to {target_name}. Preserve proper names, numbers, and natural "
            f"conversational tone. Return ONLY the translated text without "
            f"quotes or explanations.\n\n{text}"
        )

        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )

        try:
            response = await self.client.post(
                url,
                params={"key": self.api_key},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": 0.1,
                        "thinkingConfig": {"thinkingBudget": 0},
                    },
                },
                timeout=self.timeout,
            )
        except httpx.TimeoutException as exc:
            raise TranslationProviderError(
                f"Gemini API timed out: {exc}",
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise TranslationProviderError(
                f"Gemini API network error: {exc}",
                retryable=True,
            ) from exc

        if response.status_code in (429, 500, 502, 503, 504):
            raise TranslationProviderError(
                f"Gemini API temporary HTTP {response.status_code}",
                retryable=True,
            )
        if response.status_code != 200:
            raise TranslationProviderError(
                f"Gemini API HTTP {response.status_code}",
                retryable=False,
            )

        data = response.json()
        candidates = data.get("candidates", [])
        parts = (
            (candidates[0].get("content", {}).get("parts", []))
            if candidates
            else []
        )
        translated = _strip_surrounding_quotes(
            str((parts[0] if parts else {}).get("text", ""))
        )
        if not translated:
            raise TranslationProviderError(
                "Gemini API returned empty translation",
                retryable=False,
            )
        return translated

    async def translate_many(
        self,
        text: str,
        source_language: str,
        target_languages: Iterable[str],
    ) -> Dict[str, str]:
        targets = list(dict.fromkeys(target_languages))
        tasks = [
            self.translate(text, source_language, target) for target in targets
        ]
        results = await asyncio.gather(*tasks)
        return dict(zip(targets, results))

    async def health_check(self) -> Dict[str, object]:
        return {
            "provider": self.name,
            "configured": bool(self.api_key),
            "model": self.model,
        }


class OllamaTranslateProvider(TranslationProvider):
    """Local/tunnelled Ollama TranslateGemma provider preserved for dev/fallback."""

    name = "ollama"

    def __init__(
        self,
        client: httpx.AsyncClient,
        url: str = "http://127.0.0.1:11434/api/generate",
        model: str = "translategemma:4b",
        token: str = "",
        timeout: float = 30.0,
    ) -> None:
        self.client = client
        self.url = url
        self.model = model
        self.token = token
        self.timeout = timeout

    async def translate(
        self,
        text: str,
        source_language: str,
        target_language: str,
    ) -> str:
        source_name = LANGUAGE_NAMES.get(source_language, source_language)
        target_name = LANGUAGE_NAMES.get(target_language, target_language)

        prompt = (
            f"You are a professional real-time translator.\n\n"
            f"Translate the complete conversation caption from {source_name} to {target_name}.\n\n"
            f"Rules:\n"
            f"- Preserve people's names and numbers.\n"
            f"- Use natural conversational language.\n"
            f"- Return ONLY the translated sentence without quotation marks.\n\n"
            f"Source language: {source_name}\n"
            f"Target language: {target_name}\n\n"
            f"Text:\n{text}"
        )

        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        try:
            response = await self.client.post(
                self.url,
                headers=headers,
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0.1},
                },
                timeout=self.timeout,
            )
        except httpx.TimeoutException as exc:
            raise TranslationProviderError(
                f"Ollama request timed out: {exc}",
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise TranslationProviderError(
                f"Could not connect to Ollama: {exc}",
                retryable=True,
            ) from exc

        if response.status_code != 200:
            raise TranslationProviderError(
                f"Ollama HTTP {response.status_code}",
                retryable=response.status_code >= 500,
            )

        data = response.json()
        translated = _strip_surrounding_quotes(str(data.get("response", "")))
        if not translated:
            raise TranslationProviderError(
                "Ollama returned empty response",
                retryable=False,
            )
        return translated

    async def translate_many(
        self,
        text: str,
        source_language: str,
        target_languages: Iterable[str],
    ) -> Dict[str, str]:
        targets = list(dict.fromkeys(target_languages))
        tasks = [
            self.translate(text, source_language, target) for target in targets
        ]
        results = await asyncio.gather(*tasks)
        return dict(zip(targets, results))

    async def health_check(self) -> Dict[str, object]:
        return {
            "provider": self.name,
            "configured": bool(self.url),
            "model": self.model,
            "token_configured": bool(self.token),
        }


class MyMemoryTranslateProvider(TranslationProvider):
    """Free public MyMemory Translation API ($0, no API key required)."""

    name = "mymemory"

    def __init__(
        self,
        client: httpx.AsyncClient,
        email: str = "",
        timeout: float = 8.0,
    ) -> None:
        self.client = client
        self.email = email.strip()
        self.timeout = timeout

    async def _translate_chunk(
        self,
        chunk: str,
        source_language: str,
        target_language: str,
    ) -> str:
        params = {
            "q": chunk,
            "langpair": f"{source_language}|{target_language}",
        }
        if self.email:
            params["de"] = self.email

        try:
            response = await self.client.get(
                "https://api.mymemory.translated.net/get",
                params=params,
                timeout=self.timeout,
            )
        except httpx.TimeoutException as exc:
            raise TranslationProviderError(
                f"MyMemory timed out: {exc}",
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise TranslationProviderError(
                f"MyMemory network error: {exc}",
                retryable=True,
            ) from exc

        if response.status_code in (429, 500, 502, 503, 504):
            raise TranslationProviderError(
                f"MyMemory temporary HTTP {response.status_code}",
                retryable=True,
            )
        if response.status_code != 200:
            raise TranslationProviderError(
                f"MyMemory HTTP {response.status_code}",
                retryable=False,
            )

        data = response.json()
        resp_status = int(data.get("responseStatus", 200) or 200)
        translated = html.unescape(
            str(data.get("responseData", {}).get("translatedText", "")).strip()
        )

        # Prefer neural MT ("MT!") or curated corpora over crowdsourced "Public Web" entries
        matches = data.get("matches") or []
        for preferred_source in ("MT!", "MateCat", "Public_Corpora"):
            preferred = next(
                (
                    m
                    for m in matches
                    if m.get("created-by") == preferred_source
                    and str(m.get("translation", "")).strip()
                    and float(m.get("match", 0) or 0) >= 0.85
                ),
                None,
            )
            if preferred:
                translated = html.unescape(str(preferred["translation"]).strip())
                break

        if resp_status == 429 or "MYMEMORY WARNING" in translated.upper():
            raise TranslationProviderError(
                "MyMemory daily free character quota reached. Add a free GEMINI_API_KEY for higher limits.",
                retryable=False,
            )
        if resp_status != 200 or not translated:
            raise TranslationProviderError(
                f"MyMemory error status {resp_status}",
                retryable=False,
            )
        return translated

    async def translate(
        self,
        text: str,
        source_language: str,
        target_language: str,
    ) -> str:
        chunks = _split_utf8_chunks(text)
        if not chunks:
            return text
        translated_parts = []
        for chunk in chunks:
            translated_parts.append(
                await self._translate_chunk(chunk, source_language, target_language)
            )
        return " ".join(translated_parts)

    async def translate_many(
        self,
        text: str,
        source_language: str,
        target_languages: Iterable[str],
    ) -> Dict[str, str]:
        targets = list(dict.fromkeys(target_languages))
        tasks = [
            self.translate(text, source_language, target) for target in targets
        ]
        results = await asyncio.gather(*tasks)
        return dict(zip(targets, results))

    async def health_check(self) -> Dict[str, object]:
        return {
            "provider": self.name,
            "configured": True,
            "email_configured": bool(self.email),
        }
