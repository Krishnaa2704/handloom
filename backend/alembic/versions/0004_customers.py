"""optional customer accounts: profiles, synced wishlists, deletion requests

Additive. Customers get their own tables, separate from staff `users`, and
enquiries gain a nullable link to the customer who sent them while signed in.
Existing enquiries stay unlinked: guest enquiries are never matched to accounts
by email or phone.

Revision ID: 0004_customers
Revises: 0003
Create Date: 2026-11-29
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_customers"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("firebase_uid", sa.String(128), nullable=False),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("email_verified", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("firebase_uid", name="uq_customers_firebase_uid"),
    )
    op.create_index("ix_customers_email", "customers", ["email"])

    op.create_table(
        "customer_profiles",
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("full_name", sa.String(120), nullable=True),
        sa.Column("phone", sa.String(32), nullable=True),
        sa.Column("city", sa.String(120), nullable=True),
        sa.Column("marketing_consent", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("marketing_consent_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("customer_id"),
    )

    op.create_table(
        "customer_wishlist_items",
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("customer_id", "product_id"),
    )
    op.create_index("ix_customer_wishlist_items_product_id", "customer_wishlist_items", ["product_id"])

    op.create_table(
        "customer_deletion_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(12), server_default="pending", nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("handled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("handled_by_id", sa.Integer(), nullable=True),
        sa.Column("handling_note", sa.Text(), nullable=True),
        sa.CheckConstraint("status IN ('pending', 'handled')", name="ck_customer_deletion_requests_status"),
        sa.CheckConstraint("status = 'pending' OR handled_at IS NOT NULL", name="ck_customer_deletion_requests_handled_at"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["handled_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_customer_deletion_requests_customer_id", "customer_deletion_requests", ["customer_id"])
    op.create_index(
        "uq_customer_deletion_requests_pending", "customer_deletion_requests", ["customer_id"], unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )

    op.add_column("enquiries", sa.Column("customer_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_enquiries_customer_id_customers", "enquiries", "customers", ["customer_id"], ["id"], ondelete="SET NULL"
    )
    op.create_index("ix_enquiries_customer_id", "enquiries", ["customer_id"])


def downgrade() -> None:
    # Removes customer accounts. Enquiries themselves are kept; only their account link goes.
    op.drop_index("ix_enquiries_customer_id", table_name="enquiries")
    op.drop_constraint("fk_enquiries_customer_id_customers", "enquiries", type_="foreignkey")
    op.drop_column("enquiries", "customer_id")
    op.drop_index("uq_customer_deletion_requests_pending", table_name="customer_deletion_requests")
    op.drop_index("ix_customer_deletion_requests_customer_id", table_name="customer_deletion_requests")
    op.drop_table("customer_deletion_requests")
    op.drop_index("ix_customer_wishlist_items_product_id", table_name="customer_wishlist_items")
    op.drop_table("customer_wishlist_items")
    op.drop_table("customer_profiles")
    op.drop_index("ix_customers_email", table_name="customers")
    op.drop_table("customers")
