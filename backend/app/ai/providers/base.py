from dataclasses import dataclass, field
from typing import Protocol

from PIL import Image


@dataclass
class GenerationRequest:
    source: Image.Image
    prompt: str
    params: dict
    product: dict = field(default_factory=dict)


@dataclass
class GenerationResult:
    image_bytes: bytes
    metadata: dict


class ProviderError(Exception):
    """Raised for failures the job should report and allow retrying."""


class ImageProvider(Protocol):
    name: str

    def generate(self, req: GenerationRequest) -> GenerationResult: ...
