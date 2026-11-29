from ...core.config import get_settings
from .base import GenerationRequest, GenerationResult, ImageProvider, ProviderError


def get_provider() -> ImageProvider:
    name = get_settings().ai_provider
    if name == "http":
        from .http import HttpProvider

        return HttpProvider()
    from .mock import MockProvider

    return MockProvider()


__all__ = ["GenerationRequest", "GenerationResult", "ImageProvider", "ProviderError", "get_provider"]
