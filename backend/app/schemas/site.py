"""Business settings, homepage CMS and SEO feeds.

Everything an admin types here is plain text or a validated link. HTML is never
accepted: `<` and `>` are rejected outright, and links must be https (or an
internal path for banners), so nothing can smuggle markup or scripts onto the site.
"""
import re
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from .catalog import MaterialOut
from .common import UserRef
from .engagement import SiteInfo

SoldOutPolicy = Literal["show", "demote", "hide"]

# The homepage is assembled from these known sections only, in this default
# order (the current storefront order). Unknown keys are rejected.
HOMEPAGE_SECTIONS: tuple[tuple[str, str], ...] = (
    ("showroom", "3D showroom of featured sarees"),
    ("promises", "Our promises strip"),
    ("whats_new", "What's new"),
    ("banners", "Promotional banners"),
    ("shop_by_weave", "Shop by weave"),
    ("recent_photos", "Recently updated photos"),
    ("wholesale", "Wholesale enquiries"),
    ("our_picks", "Our pick this month"),
    ("shop_by_price", "Shop by price"),
    ("story", "Story band (weaves)"),
    ("wedding", "For the wedding trunk"),
    ("how_buying", "How buying works"),
    ("instagram", "Instagram posts and reels"),
)
SECTION_KEYS = tuple(k for k, _ in HOMEPAGE_SECTIONS)

_HTML = re.compile(r"[<>]")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WHATSAPP = re.compile(r"^[1-9][0-9]{7,14}$")
_PHONE = re.compile(r"^\+?[0-9(][0-9 ()\-]{5,30}$")
# Internal paths only: "/sarees?occasion=Wedding", "/collections/banarasi".
_LINK_PATH = re.compile(r"^/(?![/\\])[A-Za-z0-9\-._~/%?=&+,#]*$")
_INSTAGRAM_PATH = re.compile(r"^/(?:[A-Za-z0-9._]{1,30}/)?(p|reel|reels|tv)/([A-Za-z0-9_-]{4,64})/?$")
INSTAGRAM_HOSTS = ("instagram.com", "www.instagram.com", "m.instagram.com")
SOCIAL_HOSTS = {
    "instagram_url": ("instagram.com",),
    "facebook_url": ("facebook.com", "fb.com"),
    "youtube_url": ("youtube.com", "youtu.be"),
}


def plain_text(value: str | None, *, multiline: bool = False) -> str | None:
    """Trim; empty becomes None; reject markup and control characters."""
    if value is None:
        return None
    v = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not v:
        return None
    if _HTML.search(v):
        raise ValueError("Use plain text: the characters < and > are not allowed")
    if _CONTROL.search(v):
        raise ValueError("Remove special characters")
    if "\n" in v:
        if not multiline:
            raise ValueError("Keep this to a single line")
        v = "\n".join(line.strip() for line in v.split("\n"))
        v = re.sub(r"\n{3,}", "\n\n", v)
    return v


def https_url(value: str | None, hosts: tuple[str, ...] | None = None) -> str | None:
    """An absolute https link, optionally on one of `hosts` (or their subdomains)."""
    if value is None or not value.strip():
        return None
    v = value.strip()
    if len(v) > 300:
        raise ValueError("Keep the link under 300 characters")
    if any(c.isspace() for c in v) or _HTML.search(v) or any(c in v for c in "\"'\\`"):
        raise ValueError("This doesn't look like a web link")
    try:
        parts = urlsplit(v)
        port = parts.port
    except ValueError:
        raise ValueError("This doesn't look like a web link")
    if parts.scheme.lower() != "https":
        raise ValueError("Use a secure link that starts with https://")
    host = (parts.hostname or "").lower().rstrip(".")
    if not host or "." not in host or parts.username or parts.password or port not in (None, 443):
        raise ValueError("This doesn't look like a web link")
    if hosts and not any(host == h or host.endswith("." + h) for h in hosts):
        raise ValueError(f"Use a link on {hosts[0]}")
    return urlunsplit(("https", host, parts.path or "/", parts.query, parts.fragment))


def instagram_post_url(value: str) -> str:
    """https link to an Instagram post, reel or IGTV video, normalised (tracking query removed)."""
    v = (value or "").strip()
    url = https_url(v, ("instagram.com",))
    if url is None:
        raise ValueError("Paste the link to an Instagram post or reel")
    parts = urlsplit(url)
    if parts.hostname not in INSTAGRAM_HOSTS:
        raise ValueError("Use a link on instagram.com")
    m = _INSTAGRAM_PATH.match(parts.path)
    if not m:
        raise ValueError("Use the link of a single post or reel, like https://www.instagram.com/reel/ABC123/")
    kind, code = m.groups()
    kind = "reel" if kind == "reels" else kind
    return f"https://www.instagram.com/{kind}/{code}/"


def internal_path(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    v = value.strip()
    if not _LINK_PATH.match(v) or ".." in v:
        raise ValueError("Use a page on this website, starting with /, for example /collections/banarasi")
    return v


def _utc(v: datetime | None) -> datetime | None:
    if v is None:
        return None
    return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v.astimezone(timezone.utc)


# ---------------- business settings ----------------
class PublicSiteInfo(SiteInfo):
    """`/site`. The original four fields keep their names and types ("" when unset)."""

    store_name: str
    opening_hours: str | None = None
    instagram_url: str | None = None
    facebook_url: str | None = None
    youtube_url: str | None = None
    announcement_text: str | None = None


SETTINGS_FIELDS = (
    "store_name", "whatsapp_number", "phone", "email", "address", "opening_hours",
    "instagram_url", "facebook_url", "youtube_url", "announcement_text", "sold_out_policy",
)
REQUIRED_SETTINGS = {"store_name", "whatsapp_number", "sold_out_policy"}


class SiteSettingsPatch(BaseModel):
    """Only the fields sent are changed. Send null (or "") to clear an optional field."""

    store_name: str | None = Field(default=None, max_length=80)
    whatsapp_number: str | None = Field(default=None, max_length=20)
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    address: str | None = Field(default=None, max_length=300)
    opening_hours: str | None = Field(default=None, max_length=300)
    instagram_url: str | None = Field(default=None, max_length=300)
    facebook_url: str | None = Field(default=None, max_length=300)
    youtube_url: str | None = Field(default=None, max_length=300)
    announcement_text: str | None = Field(default=None, max_length=160)
    sold_out_policy: SoldOutPolicy | None = None

    @field_validator("email", mode="before")
    @classmethod
    def _blank_email(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("store_name")
    @classmethod
    def _name(cls, v):
        v = plain_text(v)
        if v is not None and len(v) < 2:
            raise ValueError("Enter the shop name")
        return v

    @field_validator("whatsapp_number")
    @classmethod
    def _whatsapp(cls, v):
        if v is None or not v.strip():
            return None
        v = v.strip()
        if not _WHATSAPP.match(v):
            raise ValueError("Digits only, with the country code and no + or spaces, for example 919876543210")
        return v

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        if v is None or not v.strip():
            return None
        v = re.sub(r"\s+", " ", v.strip())
        digits = re.sub(r"\D", "", v)
        if not _PHONE.match(v) or not 7 <= len(digits) <= 15:
            raise ValueError("Enter a phone number like +91 98765 43210")
        return v

    @field_validator("address", "opening_hours")
    @classmethod
    def _multiline(cls, v):
        return plain_text(v, multiline=True)

    @field_validator("announcement_text")
    @classmethod
    def _announcement(cls, v):
        return plain_text(v)

    @field_validator("instagram_url", "facebook_url", "youtube_url")
    @classmethod
    def _social(cls, v, info):
        return https_url(v, SOCIAL_HOSTS[info.field_name])


class SiteSettingsOut(BaseModel):
    store_name: str
    whatsapp_number: str
    phone: str | None
    email: str | None
    address: str | None
    opening_hours: str | None
    instagram_url: str | None
    facebook_url: str | None
    youtube_url: str | None
    announcement_text: str | None
    sold_out_policy: SoldOutPolicy
    updated_at: datetime | None
    updated_by: UserRef | None


# ---------------- homepage sections ----------------
class SectionIn(BaseModel):
    key: str = Field(min_length=1, max_length=40)
    is_visible: bool = True
    # Optional replacement for the section's heading.
    title: str | None = Field(default=None, max_length=80)

    @field_validator("key")
    @classmethod
    def _known(cls, v):
        if v not in SECTION_KEYS:
            raise ValueError("Unknown homepage section")
        return v

    @field_validator("title")
    @classmethod
    def _title(cls, v):
        return plain_text(v)


class SectionsUpdate(BaseModel):
    """Sections in display order. Sections left out keep their state and go last."""

    sections: list[SectionIn] = Field(min_length=1, max_length=len(SECTION_KEYS))

    @model_validator(mode="after")
    def _unique(self):
        keys = [s.key for s in self.sections]
        if len(keys) != len(set(keys)):
            raise ValueError("Each section can appear only once")
        return self


class SectionPublic(BaseModel):
    key: str
    title: str | None = None


class SectionAdmin(SectionPublic):
    label: str
    is_visible: bool
    position: int


# ---------------- banners ----------------
class BannerIn(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    subtitle: str | None = Field(default=None, max_length=300)
    link_path: str | None = Field(default=None, max_length=300)
    link_label: str | None = Field(default=None, max_length=40)
    image_alt: str | None = Field(default=None, max_length=200)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool = True

    @field_validator("title", "link_label", "image_alt")
    @classmethod
    def _single(cls, v):
        return plain_text(v)

    @field_validator("subtitle")
    @classmethod
    def _sub(cls, v):
        return plain_text(v, multiline=True)

    @field_validator("link_path")
    @classmethod
    def _path(cls, v):
        return internal_path(v)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def _tz(cls, v):
        return _utc(v)

    @model_validator(mode="after")
    def _check(self):
        if not self.title or len(self.title) < 2:
            raise ValueError("Give the banner a title")
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("The end date must be after the start date")
        if self.link_label and not self.link_path:
            raise ValueError("Add the page the button should open")
        return self


class BannerPublic(BaseModel):
    id: int
    title: str
    subtitle: str | None
    link_path: str | None
    link_label: str | None
    image_url: str | None
    thumb_url: str | None
    image_width: int | None
    image_height: int | None
    image_alt: str | None


class BannerAdmin(BannerPublic):
    starts_at: datetime | None
    ends_at: datetime | None
    is_active: bool
    position: int
    # live | scheduled | ended | hidden
    status: Literal["live", "scheduled", "ended", "hidden"]
    created_at: datetime
    updated_at: datetime


# ---------------- Instagram ----------------
class InstagramIn(BaseModel):
    url: str = Field(max_length=300)
    caption: str | None = Field(default=None, max_length=200)
    is_active: bool = True

    @field_validator("url")
    @classmethod
    def _url(cls, v):
        return instagram_post_url(v)

    @field_validator("caption")
    @classmethod
    def _caption(cls, v):
        return plain_text(v)


class InstagramPublic(BaseModel):
    id: int
    url: str
    caption: str | None
    thumb_url: str | None
    image_width: int | None
    image_height: int | None


class InstagramAdmin(InstagramPublic):
    is_active: bool
    position: int
    created_at: datetime
    updated_at: datetime


class OrderIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)


class HomepagePublic(BaseModel):
    sections: list[SectionPublic]
    banners: list[BannerPublic]
    instagram: list[InstagramPublic]


class HomepageAdmin(BaseModel):
    sections: list[SectionAdmin]
    banners: list[BannerAdmin]
    instagram: list[InstagramAdmin]


# ---------------- collections and SEO ----------------
class OccasionOut(BaseModel):
    slug: str
    name: str
    count: int


class OccasionDetail(OccasionOut):
    # Every spelling stored on products for this occasion; pass them to /products?occasion=.
    values: list[str]


class MaterialWithCount(MaterialOut):
    product_count: int = 0


class SitemapEntry(BaseModel):
    slug: str
    last_modified: datetime | None = None
    image: str | None = None


class SitemapData(BaseModel):
    products: list[SitemapEntry]
    categories: list[SitemapEntry]
    materials: list[SitemapEntry]
    occasions: list[SitemapEntry]
