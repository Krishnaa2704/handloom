from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from ..core.enums import Availability
from .catalog import CategoryOut, ColorOut, MaterialOut, TagOut
from .common import UserRef

Money = Decimal


# ---------------- public responses ----------------
class ImagePublic(BaseModel):
    id: int
    url: str
    thumb_url: str
    kind: str
    is_ai: bool
    alt_text: str | None
    width: int
    height: int


class VariantPublic(BaseModel):
    id: int
    name: str
    sku: str
    color: ColorOut | None
    price: float
    availability: str
    image_id: int | None
    # available | limited | confirm | sold_out, derived from stock. Never a count.
    availability_state: str = "confirm"


class ProductCard(BaseModel):
    id: int
    name: str
    slug: str
    price: float
    compare_at_price: float | None
    currency: str
    availability: str
    is_featured: bool
    weave_type: str | None
    category: CategoryOut | None
    material: MaterialOut | None
    primary_color: ColorOut | None
    image: ImagePublic | None
    hover_image: ImagePublic | None
    has_ai_preview: bool
    published_at: datetime | None
    media_published_at: datetime | None = None
    # available | limited | confirm | sold_out, derived from stock. Never a count.
    availability_state: str = "confirm"


class ProductDetail(ProductCard):
    sku: str
    short_description: str | None
    description: str | None
    pattern: str | None
    occasion: str | None
    region: str | None
    border_type: str | None
    pallu_details: str | None
    zari_details: str | None
    length_m: float | None
    width_m: float | None
    has_blouse_piece: bool
    blouse_description: str | None
    care_instructions: str | None
    handloom_verified: bool
    artisan_info: str | None
    # Exact stock is private; customers only see that few pieces remain.
    limited_availability: bool
    secondary_colors: list[ColorOut]
    tags: list[TagOut]
    images: list[ImagePublic]
    variants: list[VariantPublic]


class SearchSuggestion(BaseModel):
    name: str
    slug: str
    price: float
    thumb_url: str | None
    category: str | None


# ---------------- staff requests ----------------
class VariantWrite(BaseModel):
    id: int | None = None
    name: str = Field(min_length=1, max_length=120)
    sku: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9-_]+$")
    color_id: int | None = None
    price_override: Money | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    availability: Availability = Availability.IN_STOCK
    image_id: int | None = None


class ProductWrite(BaseModel):
    """Fields staff can edit. Status is never set here; use workflow actions."""

    name: str = Field(min_length=3, max_length=200)
    sku: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9-_]+$")
    slug: str | None = Field(default=None, max_length=220, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    short_description: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=10000)

    price: Money = Field(ge=0, max_digits=10, decimal_places=2)
    compare_at_price: Money | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    currency: Literal["INR"] = "INR"
    availability: Availability = Availability.IN_STOCK
    stock_quantity: int | None = Field(default=None, ge=0, le=100000)
    is_featured: bool = False

    category_id: int | None = None
    material_id: int | None = None
    primary_color_id: int | None = None
    secondary_color_ids: list[int] = Field(default_factory=list, max_length=10)
    tags: list[str] = Field(default_factory=list, max_length=20)
    pattern: str | None = Field(default=None, max_length=120)
    occasion: str | None = Field(default=None, max_length=120)
    region: str | None = Field(default=None, max_length=120)
    search_keywords: str | None = Field(default=None, max_length=500)

    weave_type: str | None = Field(default=None, max_length=120)
    border_type: str | None = Field(default=None, max_length=160)
    pallu_details: str | None = Field(default=None, max_length=300)
    zari_details: str | None = Field(default=None, max_length=200)
    length_m: Decimal | None = Field(default=None, gt=0, le=15, max_digits=4, decimal_places=2)
    width_m: Decimal | None = Field(default=None, gt=0, le=3, max_digits=4, decimal_places=2)
    has_blouse_piece: bool = True
    blouse_description: str | None = Field(default=None, max_length=300)
    care_instructions: str | None = Field(default=None, max_length=2000)
    handloom_verified: bool = False
    artisan_info: str | None = Field(default=None, max_length=2000)

    variants: list[VariantWrite] = Field(default_factory=list, max_length=30)

    # Optimistic concurrency: the `updated_at` the client last loaded. When given,
    # the save is refused with 409 `edit_conflict` if the product changed since.
    expected_updated_at: datetime | None = None

    @field_validator(
        "name", "short_description", "description", "pattern", "occasion", "region",
        "weave_type", "border_type", "pallu_details", "zari_details", "blouse_description",
        "care_instructions", "artisan_info", "search_keywords", mode="before",
    )
    @classmethod
    def strip_text(cls, v):
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, v: list[str]) -> list[str]:
        seen, out = set(), []
        for t in v:
            t = t.strip()
            if t and len(t) <= 80 and t.lower() not in seen:
                seen.add(t.lower())
                out.append(t)
        return out

    @model_validator(mode="after")
    def check_prices(self):
        if self.compare_at_price is not None and self.compare_at_price < self.price:
            raise ValueError("Compare-at price must be greater than or equal to the price")
        if self.artisan_info and not self.handloom_verified:
            raise ValueError("Artisan details can only be added when handloom origin is verified")
        return self


class ImageUpdate(BaseModel):
    alt_text: str | None = Field(default=None, max_length=300)
    status: Literal["approved", "rejected", "pending"] | None = None


class ImageReorder(BaseModel):
    image_ids: list[int] = Field(min_length=1, max_length=100)


class ReviewDecision(BaseModel):
    comment: str | None = Field(default=None, max_length=4000)


class CommentIn(BaseModel):
    comment: str = Field(min_length=1, max_length=4000)


# ---------------- staff responses ----------------
class ImageStaff(BaseModel):
    id: int
    url: str
    thumb_url: str
    kind: str
    status: str
    alt_text: str | None
    sort_order: int
    width: int
    height: int
    file_size: int
    original_filename: str | None
    uploaded_by_id: int | None
    created_at: datetime
    upload_key: str | None = None


class VariantStaff(BaseModel):
    id: int
    name: str
    sku: str
    color_id: int | None
    price_override: float | None
    availability: str
    image_id: int | None


class ReviewEntry(BaseModel):
    id: int
    action: str
    from_status: str | None
    to_status: str | None
    comment: str | None
    author: UserRef | None
    created_at: datetime


class CompletenessIssue(BaseModel):
    field: str
    message: str


class ProductStaffListItem(BaseModel):
    id: int
    sku: str
    name: str
    slug: str
    status: str
    price: float
    availability: str
    category: str | None
    thumb_url: str | None
    image_count: int
    created_by: UserRef | None
    submitted_by: UserRef | None
    submitted_at: datetime | None
    updated_at: datetime
    rejection_reason: str | None


class ProductStaff(BaseModel):
    id: int
    sku: str
    name: str
    slug: str
    status: str
    short_description: str | None
    description: str | None
    price: float
    compare_at_price: float | None
    currency: str
    availability: str
    stock_quantity: int | None
    is_featured: bool
    category_id: int | None
    material_id: int | None
    primary_color_id: int | None
    secondary_color_ids: list[int]
    tags: list[str]
    pattern: str | None
    occasion: str | None
    region: str | None
    search_keywords: str | None
    weave_type: str | None
    border_type: str | None
    pallu_details: str | None
    zari_details: str | None
    length_m: float | None
    width_m: float | None
    has_blouse_piece: bool
    blouse_description: str | None
    care_instructions: str | None
    handloom_verified: bool
    artisan_info: str | None
    images: list[ImageStaff]
    variants: list[VariantStaff]
    created_by: UserRef | None
    submitted_by: UserRef | None
    submitted_at: datetime | None
    reviewed_at: datetime | None
    approved_at: datetime | None
    rejection_reason: str | None
    published_at: datetime | None
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime
    reviews: list[ReviewEntry]
    allowed_actions: list[str]
    can_edit: bool
    # What still blocks "submit for review" (empty when ready).
    completeness: list[CompletenessIssue] = []


class AssistIssue(BaseModel):
    field: str
    severity: Literal["error", "warning", "info"]
    message: str


class AssistSuggestions(BaseModel):
    short_description: str | None = None
    description: str | None = None
    tags: list[str] = []
    search_keywords: str | None = None
    alt_texts: dict[int, str] = {}


class AssistResult(BaseModel):
    ready_to_submit: bool
    issues: list[AssistIssue]
    suggestions: AssistSuggestions
    note: str
