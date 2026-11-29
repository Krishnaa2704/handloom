"""enquiry references, idempotency, wholesale and quotes

Additive. Existing enquiries keep their old "ENQ-<id>" reference so anything
already given to customers still matches.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-29
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_STATUSES = "'initiated', 'new', 'contacted', 'quoted', 'converted', 'closed', 'spam'"
OLD_STATUSES = "'new', 'contacted', 'closed'"


def upgrade() -> None:
    op.add_column("enquiries", sa.Column("reference", sa.String(20), nullable=True))
    op.execute("UPDATE enquiries SET reference = 'ENQ-' || id")
    op.alter_column("enquiries", "reference", nullable=False)
    op.create_unique_constraint("uq_enquiries_reference", "enquiries", ["reference"])

    op.add_column("enquiries", sa.Column("idempotency_key", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_enquiries_idempotency_key", "enquiries", ["idempotency_key"])

    op.add_column("enquiries", sa.Column("enquiry_type", sa.String(12), server_default="retail", nullable=False))
    op.create_index("ix_enquiries_enquiry_type", "enquiries", ["enquiry_type"])
    op.create_check_constraint("ck_enquiries_type", "enquiries", "enquiry_type IN ('retail', 'wholesale')")
    op.add_column("enquiries", sa.Column("business_name", sa.String(160), nullable=True))
    op.add_column("enquiries", sa.Column("quoted_amount", sa.Numeric(12, 2), nullable=True))
    op.add_column("enquiries", sa.Column("quote_valid_until", sa.Date(), nullable=True))
    op.create_check_constraint("ck_enquiries_quote_nonneg", "enquiries", "quoted_amount IS NULL OR quoted_amount >= 0")

    op.drop_constraint("ck_enquiries_status", "enquiries", type_="check")
    op.create_check_constraint("ck_enquiries_status", "enquiries", f"status IN ({NEW_STATUSES})")

    op.add_column("enquiry_items", sa.Column("quantity", sa.Integer(), server_default="1", nullable=False))
    op.create_check_constraint("ck_enquiry_items_quantity", "enquiry_items", "quantity >= 1")


def downgrade() -> None:
    op.drop_constraint("ck_enquiry_items_quantity", "enquiry_items", type_="check")
    op.drop_column("enquiry_items", "quantity")
    # Fold new statuses back into the old set before restoring the old constraint.
    op.execute("UPDATE enquiries SET status = 'new' WHERE status = 'initiated'")
    op.execute("UPDATE enquiries SET status = 'contacted' WHERE status = 'quoted'")
    op.execute("UPDATE enquiries SET status = 'closed' WHERE status IN ('converted', 'spam')")
    op.drop_constraint("ck_enquiries_status", "enquiries", type_="check")
    op.create_check_constraint("ck_enquiries_status", "enquiries", f"status IN ({OLD_STATUSES})")
    op.drop_constraint("ck_enquiries_quote_nonneg", "enquiries", type_="check")
    op.drop_column("enquiries", "quote_valid_until")
    op.drop_column("enquiries", "quoted_amount")
    op.drop_column("enquiries", "business_name")
    op.drop_constraint("ck_enquiries_type", "enquiries", type_="check")
    op.drop_index("ix_enquiries_enquiry_type", table_name="enquiries")
    op.drop_column("enquiries", "enquiry_type")
    op.drop_constraint("uq_enquiries_idempotency_key", "enquiries", type_="unique")
    op.drop_column("enquiries", "idempotency_key")
    op.drop_constraint("uq_enquiries_reference", "enquiries", type_="unique")
    op.drop_column("enquiries", "reference")
