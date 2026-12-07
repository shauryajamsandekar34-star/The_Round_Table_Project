"""Modular translation provider architecture."""

from .base import TranslationProvider, TranslationProviderError, TranslationResult
from .service import (
    TranslationService,
    build_translation_provider,
    build_translation_providers,
)

__all__ = [
    "TranslationProvider",
    "TranslationProviderError",
    "TranslationResult",
    "TranslationService",
    "build_translation_provider",
    "build_translation_providers",
]
