"""Freshness rules for the What's New and Recently Updated Photos feeds.

- `published_at` is the arrival time: set on first publish, kept on re-publish.
- `media_published_at` is when approved *original* photos last went public.
  It starts equal to `published_at` and moves forward only when a new original
  photo is approved on a product that is already published.
- Price, stock, description and AI-preview changes never touch either value.
"""
from datetime import datetime, timezone

from ..core.enums import ImageKind, ImageStatus, ProductStatus as S
from ..models import Product, ProductImage


def now() -> datetime:
    return datetime.now(timezone.utc)


def on_image_approved(p: Product, img: ProductImage, at: datetime | None = None) -> None:
    """Call whenever an image's status becomes approved."""
    at = at or now()
    img.approved_at = at
    if img.kind == ImageKind.ORIGINAL and p.status == S.PUBLISHED:
        p.media_published_at = at


def on_published(p: Product, at: datetime | None = None) -> None:
    at = at or now()
    p.published_at = p.published_at or at
    p.media_published_at = p.media_published_at or p.published_at


def on_restored(p: Product) -> None:
    """Restoring from the archive starts the listing over."""
    p.published_at = None
    p.media_published_at = None


def has_other_public_original(p: Product, img: ProductImage) -> bool:
    return any(
        i.id != img.id and i.kind == ImageKind.ORIGINAL and i.status == ImageStatus.APPROVED for i in p.images
    )
