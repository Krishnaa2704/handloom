"""private originals of product photos

Additive. With KEEP_ORIGINALS=true the upload pipeline also stores a
metadata-free, full-resolution copy of each product photo (never served
publicly); product_images.original_key records its storage key so cleanup and
deletion can find it. Existing rows keep NULL.

Revision ID: 0008_image_originals
Revises: 0005_inventory
Create Date: 2026-11-30
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008_image_originals"
down_revision: Union[str, None] = "0005_inventory"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("product_images", sa.Column("original_key", sa.String(255), nullable=True))
    op.create_unique_constraint("uq_product_images_original_key", "product_images", ["original_key"])


def downgrade() -> None:
    op.drop_constraint("uq_product_images_original_key", "product_images", type_="unique")
    op.drop_column("product_images", "original_key")
