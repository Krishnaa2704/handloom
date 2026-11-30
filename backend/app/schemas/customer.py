"""Customer account API (`/me/...`) and the admin view of customers."""
import re
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .product import ProductCard

WISHLIST_MAX = 200
PHONE_RE = re.compile(r"^[0-9+()\-\s]{7,32}$")


def _clean(v: str | None) -> str | None:
    if v is None:
        return None
    v = " ".join(v.split())
    return v or None


# ---------------- profile ----------------
class CustomerProfileOut(BaseModel):
    email: str | None
    email_verified: bool
    full_name: str | None
    phone: str | None
    city: str | None
    marketing_consent: bool
    marketing_consent_at: datetime | None
    joined_at: datetime
    # Set while a deletion request is waiting for staff.
    deletion_requested_at: datetime | None


class CustomerProfileUpdate(BaseModel):
    # Unknown fields (roles, email, ids...) are rejected rather than ignored: nothing the
    # browser sends can change who the customer is or what they may do.
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=32)
    city: str | None = Field(default=None, max_length=120)
    marketing_consent: bool | None = None

    @field_validator("full_name", "city")
    @classmethod
    def tidy(cls, v):
        return _clean(v)

    @field_validator("full_name")
    @classmethod
    def name_length(cls, v):
        if v is not None and len(v) < 2:
            raise ValueError("Enter your full name")
        return v

    @field_validator("phone")
    @classmethod
    def phone_format(cls, v):
        v = _clean(v)
        if v is not None and not PHONE_RE.match(v):
            raise ValueError("Enter a phone number using digits, spaces, + or -")
        return v


# ---------------- wishlist ----------------
class WishlistIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Newest first, as the browser keeps them. Merged with what the account already holds.
    product_ids: list[Annotated[int, Field(ge=1)]] = Field(default_factory=list, max_length=WISHLIST_MAX)


class WishlistOut(BaseModel):
    """Published sarees only; anything unpublished since it was saved is left out."""

    product_ids: list[int]
    items: list[ProductCard]


# ---------------- enquiries ----------------
class MyEnquiryItemOut(BaseModel):
    product_name: str
    product_sku: str
    product_slug: str
    variant_name: str | None
    quantity: int
    price_at_enquiry: str
    # Whether the saree can still be viewed in the shop.
    product_available: bool


class MyEnquiryOut(BaseModel):
    reference: str
    enquiry_type: str
    channel: str
    status: str
    message: str | None
    created_at: datetime
    items: list[MyEnquiryItemOut]


# ---------------- privacy ----------------
class DeletionRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=1000)


class DeletionRequestOut(BaseModel):
    status: str
    requested_at: datetime
    handled_at: datetime | None


class ExportAccount(BaseModel):
    email: str | None
    email_verified: bool
    joined_at: datetime
    last_seen_at: datetime | None


class ExportProfile(BaseModel):
    full_name: str | None
    phone: str | None
    city: str | None
    marketing_consent: bool
    marketing_consent_at: datetime | None
    updated_at: datetime


class ExportWishlistItem(BaseModel):
    product_id: int
    name: str
    slug: str
    added_at: datetime


class ExportEnquiry(BaseModel):
    reference: str
    enquiry_type: str
    channel: str
    status: str
    created_at: datetime
    # Contact details exactly as entered on the enquiry.
    name: str | None
    email: str | None
    phone: str | None
    city: str | None
    business_name: str | None
    message: str | None
    items: list[MyEnquiryItemOut]


class CustomerExport(BaseModel):
    exported_at: datetime
    account: ExportAccount
    profile: ExportProfile
    wishlist: list[ExportWishlistItem]
    enquiries: list[ExportEnquiry]
    deletion_requests: list[DeletionRequestOut]


# ---------------- admin ----------------
class AdminDeletionRequestOut(BaseModel):
    id: int
    requested_at: datetime
    reason: str | None


class AdminCustomerOut(BaseModel):
    id: int
    email: str | None
    email_verified: bool
    full_name: str | None
    phone: str | None
    city: str | None
    marketing_consent: bool
    marketing_consent_at: datetime | None
    joined_at: datetime
    last_seen_at: datetime | None
    enquiry_count: int
    pending_deletion_request: AdminDeletionRequestOut | None


class DeletionHandledIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=1000)
