"""client request keys for photo uploads and draft creation

Additive. Phones on patchy mobile data retry when a response is lost:

- product_images.upload_key: the Idempotency-Key sent with one photo upload,
  unique per product, so a retry returns the photo stored the first time
  instead of adding a second copy.
- products.idempotency_key: the Idempotency-Key sent when a worker's first
  autosave creates the draft, so a retried create returns the same draft.

Existing rows keep NULL (no key); PostgreSQL unique constraints allow many NULLs.

Revision ID: 0007_upload_keys
Revises: 0003
Create Date: 2026-11-29
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007_upload_keys"
down_revision: Union[str, None] = "0006_cms_settings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("product_images", sa.Column("upload_key", sa.String(64), nullable=True))
    op.create_unique_constraint(
        "uq_product_images_product_upload_key", "product_images", ["product_id", "upload_key"]
    )
    op.add_column("products", sa.Column("idempotency_key", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_products_idempotency_key", "products", ["idempotency_key"])


def downgrade() -> None:
    op.drop_constraint("uq_products_idempotency_key", "products", type_="unique")
    op.drop_column("products", "idempotency_key")
    op.drop_constraint("uq_product_images_product_upload_key", "product_images", type_="unique")
    op.drop_column("product_images", "upload_key")
