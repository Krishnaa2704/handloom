"""media freshness timestamps

Adds products.media_published_at (when approved original photos last went
public) and product_images.approved_at. Additive only; existing rows are
backfilled from timestamps they already have.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-29
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("products", sa.Column("media_published_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("product_images", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_products_status_media_published_at", "products", ["status", "media_published_at"])
    op.execute("UPDATE products SET media_published_at = published_at WHERE published_at IS NOT NULL")
    op.execute("UPDATE product_images SET approved_at = created_at WHERE status = 'approved'")


def downgrade() -> None:
    op.drop_index("ix_products_status_media_published_at", table_name="products")
    op.drop_column("product_images", "approved_at")
    op.drop_column("products", "media_published_at")
