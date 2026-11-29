"""Template for a real image-generation service.

Fill in `generate` for your provider (for example an image-editing endpoint that
accepts a reference image and a prompt). Configure with:
    AI_PROVIDER=http
    AI_PROVIDER_URL=https://...
    AI_PROVIDER_API_KEY=...
The key stays on the server; the browser never sees it.
"""
import base64
import io

import httpx

from ...core.config import get_settings
from .base import GenerationRequest, GenerationResult, ProviderError


class HttpProvider:
    name = "http"

    def generate(self, req: GenerationRequest) -> GenerationResult:
        s = get_settings()
        if not s.ai_provider_url or not s.ai_provider_api_key:
            raise ProviderError("AI_PROVIDER_URL and AI_PROVIDER_API_KEY must be set to use the http provider")
        buf = io.BytesIO()
        req.source.convert("RGB").save(buf, "JPEG", quality=92)
        payload = {
            "prompt": req.prompt,
            "image_base64": base64.b64encode(buf.getvalue()).decode(),
            "params": req.params,
        }
        try:
            resp = httpx.post(
                s.ai_provider_url,
                json=payload,
                headers={"Authorization": f"Bearer {s.ai_provider_api_key}"},
                timeout=120,
            )
            resp.raise_for_status()
            body = resp.json()
            image_bytes = base64.b64decode(body["image_base64"])
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise ProviderError(f"Provider request failed: {exc}") from exc
        return GenerationResult(image_bytes=image_bytes, metadata={"provider": self.name, **body.get("metadata", {})})
