from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, Iterable, Optional


@dataclass(slots=True)
class TranslationResult:
    """Structured translation output preserving fallback metadata."""

    text: str
    translated: bool
    provider: str
    error: Optional[str] = None
    cached: bool = False


class TranslationProviderError(Exception):
    """Raised when a translation provider fails."""

    def __init__(self, message: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class TranslationProvider(ABC):
    """Abstract base class for pluggable translation engines."""

    name: str = "base"

    @abstractmethod
    async def translate(
        self,
        text: str,
        source_language: str,
        target_language: str,
    ) -> str:
        """Translate text from source_language to target_language."""

    async def translate_many(
        self,
        text: str,
        source_language: str,
        target_languages: Iterable[str],
    ) -> Dict[str, str]:
        """Translate one utterance into multiple target languages.

        Providers that natively support multi-target translation (like Azure)
        override this to serve all targets in a single HTTP request.
        """
        results: Dict[str, str] = {}
        for target in target_languages:
            results[target] = await self.translate(
                text=text,
                source_language=source_language,
                target_language=target,
            )
        return results

    async def health_check(self) -> Dict[str, object]:
        """Return non-sensitive diagnostic status for this provider."""
        return {"provider": self.name, "configured": True}
