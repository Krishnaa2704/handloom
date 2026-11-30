"""Website content managed by admins: business settings and the homepage.

Only structured fields are stored (no HTML). The homepage is built from a fixed
registry of known section keys, see `services/homepage.py`.
"""
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base
from .base import TimestampMixin

# How sold-out listings appear in the public catalogue. Read with
# `services.site_settings.get_sold_out_policy(db)`.
SOLD_OUT_POLICIES = ("show", "demote", "hide")
SITE_SETTINGS_ID = 1


class SiteSettings(TimestampMixin, Base):
    """Exactly one row (id = 1), created from environment defaults on first read."""

    __tablename__ = "site_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_site_settings_single_row"),
        CheckConstraint(
            "sold_out_policy IN (" + ", ".join(f"'{p}'" for p in SOLD_OUT_POLICIES) + ")",
            name="ck_site_settings_sold_out_policy",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False, default=SITE_SETTINGS_ID)
    store_name: Mapped[str] = mapped_column(String(80), nullable=False)
    # Country code + number, digits only (wa.me format).
    whatsapp_number: Mapped[str] = mapped_column(String(15), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(String(300))
    opening_hours: Mapped[str | None] = mapped_column(String(300))
    instagram_url: Mapped[str | None] = mapped_column(String(300))
    facebook_url: Mapped[str | None] = mapped_column(String(300))
    youtube_url: Mapped[str | None] = mapped_column(String(300))
    announcement_text: Mapped[str | None] = mapped_column(String(160))
    sold_out_policy: Mapped[str] = mapped_column(String(10), default="show", server_default="show", nullable=False)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class HomepageSection(Base):
    """Order, visibility and an optional heading for one registry section."""

    __tablename__ = "homepage_sections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_visible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    title: Mapped[str | None] = mapped_column(String(80))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class HomepageBanner(TimestampMixin, Base):
    __tablename__ = "homepage_banners"
    __table_args__ = (
        CheckConstraint(
            "starts_at IS NULL OR ends_at IS NULL OR ends_at > starts_at", name="ck_homepage_banners_window"
        ),
        Index("ix_homepage_banners_active_position", "is_active", "position"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    subtitle: Mapped[str | None] = mapped_column(String(300))
    # Internal path only, e.g. "/collections/banarasi".
    link_path: Mapped[str | None] = mapped_column(String(300))
    link_label: Mapped[str | None] = mapped_column(String(40))
    image_key: Mapped[str | None] = mapped_column(String(255), unique=True)
    thumb_key: Mapped[str | None] = mapped_column(String(255), unique=True)
    image_width: Mapped[int | None] = mapped_column(Integer)
    image_height: Mapped[int | None] = mapped_column(Integer)
    image_alt: Mapped[str | None] = mapped_column(String(200))
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class InstagramPost(TimestampMixin, Base):
    """A link to an Instagram post or reel, shown as a card. Nothing is embedded."""

    __tablename__ = "instagram_posts"
    __table_args__ = (Index("ix_instagram_posts_active_position", "is_active", "position"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    url: Mapped[str] = mapped_column(String(300), unique=True, nullable=False)
    caption: Mapped[str | None] = mapped_column(String(200))
    image_key: Mapped[str | None] = mapped_column(String(255), unique=True)
    thumb_key: Mapped[str | None] = mapped_column(String(255), unique=True)
    image_width: Mapped[int | None] = mapped_column(Integer)
    image_height: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
