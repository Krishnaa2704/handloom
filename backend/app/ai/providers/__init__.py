from ...core.config import get_settings
from .base import GenerationRequest, GenerationResult, ImageProvider, ProviderError


class DisabledProvider:
    """AI_PROVIDER=disabled: previews are switched off (no provider configured yet)."""

    name = "disabled"

    def generate(self, req: GenerationRequest) -> GenerationResult:
        raise ProviderError("AI previews are turned off on this server (AI_PROVIDER=disabled)")


def get_provider() -> ImageProvider:
    name = get_settings().ai_provider
    if name == "disabled":
        return DisabledProvider()
    if name == "http":
        from .http import HttpProvider

        return HttpProvider()
    from .mock import MockProvider

    return MockProvider()


__all__ = ["GenerationRequest", "GenerationResult", "ImageProvider", "ProviderError", "get_provider"]
