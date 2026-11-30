"""business settings and homepage CMS

Additive: four new tables, nothing existing is changed. The settings row is
not inserted here; the API creates it from environment defaults on first read,
so existing deployments keep the contact details they already serve.

Revision ID: 0006_cms_settings
Revises: 0003
Create Date: 2026-11-29
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006_cms_settings"
# Written against 0003; the integrator re-chains it after 0004/0005.
down_revision: Union[str, None] = "0004_customers"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "site_settings",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("store_name", sa.String(length=80), nullable=False),
        sa.Column("whatsapp_number", sa.String(length=15), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("address", sa.String(length=300), nullable=True),
        sa.Column("opening_hours", sa.String(length=300), nullable=True),
        sa.Column("instagram_url", sa.String(length=300), nullable=True),
        sa.Column("facebook_url", sa.String(length=300), nullable=True),
        sa.Column("youtube_url", sa.String(length=300), nullable=True),
        sa.Column("announcement_text", sa.String(length=160), nullable=True),
        sa.Column("sold_out_policy", sa.String(length=10), server_default="show", nullable=False),
        sa.Column("updated_by_id", sa.Integer(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("id = 1", name="ck_site_settings_single_row"),
        sa.CheckConstraint("sold_out_policy IN ('show', 'demote', 'hide')", name="ck_site_settings_sold_out_policy"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "homepage_sections",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=40), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("is_visible", sa.Boolean(), nullable=False),
        sa.Column("title", sa.String(length=80), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key"),
    )

    op.create_table(
        "homepage_banners",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("subtitle", sa.String(length=300), nullable=True),
        sa.Column("link_path", sa.String(length=300), nullable=True),
        sa.Column("link_label", sa.String(length=40), nullable=True),
        sa.Column("image_key", sa.String(length=255), nullable=True),
        sa.Column("thumb_key", sa.String(length=255), nullable=True),
        sa.Column("image_width", sa.Integer(), nullable=True),
        sa.Column("image_height", sa.Integer(), nullable=True),
        sa.Column("image_alt", sa.String(length=200), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_id", sa.Integer(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "starts_at IS NULL OR ends_at IS NULL OR ends_at > starts_at", name="ck_homepage_banners_window"
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("image_key"),
        sa.UniqueConstraint("thumb_key"),
    )
    op.create_index("ix_homepage_banners_active_position", "homepage_banners", ["is_active", "position"])

    op.create_table(
        "instagram_posts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("url", sa.String(length=300), nullable=False),
        sa.Column("caption", sa.String(length=200), nullable=True),
        sa.Column("image_key", sa.String(length=255), nullable=True),
        sa.Column("thumb_key", sa.String(length=255), nullable=True),
        sa.Column("image_width", sa.Integer(), nullable=True),
        sa.Column("image_height", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("updated_by_id", sa.Integer(), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("url"),
        sa.UniqueConstraint("image_key"),
        sa.UniqueConstraint("thumb_key"),
    )
    op.create_index("ix_instagram_posts_active_position", "instagram_posts", ["is_active", "position"])


def downgrade() -> None:
    # Uploaded banner/Instagram image files stay on disk; only the rows go.
    op.drop_index("ix_instagram_posts_active_position", table_name="instagram_posts")
    op.drop_table("instagram_posts")
    op.drop_index("ix_homepage_banners_active_position", table_name="homepage_banners")
    op.drop_table("homepage_banners")
    op.drop_table("homepage_sections")
    op.drop_table("site_settings")
