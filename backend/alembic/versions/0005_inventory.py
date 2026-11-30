"""location-aware inventory: locations, balances, movement ledger, transfers

Additive only. No balances are created here: stock is recorded by counting
(opening counts or a CSV import), never inferred from products.stock_quantity.
stock_movements is append-only; a trigger rejects UPDATE and DELETE.

Revision ID: 0005_inventory
Revises: 0003
Create Date: 2026-11-29
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_inventory"
down_revision: Union[str, None] = "0007_upload_keys"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LOCATION_KINDS = "'shop', 'warehouse'"
MOVEMENT_KINDS = (
    "'receipt', 'sale_retail', 'sale_bulk', 'return', 'damage', 'adjustment', "
    "'transfer_out', 'transfer_in', 'opening_count'"
)
TRANSFER_STATUSES = "'draft', 'dispatched', 'received', 'cancelled'"
MOVEMENT_SIGN_RULE = (
    "(kind IN ('receipt', 'return', 'transfer_in') AND quantity > 0) OR "
    "(kind IN ('sale_retail', 'sale_bulk', 'damage', 'transfer_out') AND quantity < 0) OR "
    "(kind = 'adjustment' AND quantity <> 0) OR "
    "(kind = 'opening_count')"
)
MOVEMENT_TRANSFER_RULE = "(kind IN ('transfer_out', 'transfer_in')) = (transfer_id IS NOT NULL)"


def _variant_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["variant_id", "product_id"],
        ["product_variants.id", "product_variants.product_id"],
        name=f"fk_{table}_variant_product",
        ondelete="RESTRICT",
    )


def upgrade() -> None:
    # Lets the stock tables require that a variant belongs to the row's product.
    op.create_unique_constraint("uq_product_variants_id_product", "product_variants", ["id", "product_id"])

    op.create_table(
        "locations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_locations_code"),
        sa.CheckConstraint(f"kind IN ({LOCATION_KINDS})", name="ck_locations_kind"),
        sa.CheckConstraint("code = upper(code) AND length(code) >= 2", name="ck_locations_code"),
    )

    op.create_table(
        "worker_locations",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.Column("is_current", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("assigned_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assigned_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("user_id", "location_id"),
    )
    op.create_index("ix_worker_locations_location_id", "worker_locations", ["location_id"])
    op.create_index(
        "uq_worker_locations_current", "worker_locations", ["user_id"], unique=True,
        postgresql_where=sa.text("is_current"),
    )

    op.create_table(
        "inventory_balances",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("variant_id", sa.Integer(), nullable=True),
        sa.Column("on_hand", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("in_transit", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        _variant_fk("inventory_balances"),
        sa.CheckConstraint("on_hand >= 0", name="ck_inventory_balances_on_hand"),
        sa.CheckConstraint("in_transit >= 0", name="ck_inventory_balances_in_transit"),
    )
    op.create_index(
        "uq_inventory_balances_product_item", "inventory_balances", ["location_id", "product_id"], unique=True,
        postgresql_where=sa.text("variant_id IS NULL"),
    )
    op.create_index(
        "uq_inventory_balances_variant_item", "inventory_balances", ["location_id", "variant_id"], unique=True,
        postgresql_where=sa.text("variant_id IS NOT NULL"),
    )
    op.create_index("ix_inventory_balances_product_id", "inventory_balances", ["product_id"])
    op.create_index("ix_inventory_balances_variant_id", "inventory_balances", ["variant_id"])

    op.create_table(
        "stock_transfers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("from_location_id", sa.Integer(), nullable=False),
        sa.Column("to_location_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), server_default=sa.text("'draft'"), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("idempotency_key", sa.String(80), nullable=True),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("dispatched_by_id", sa.Integer(), nullable=True),
        sa.Column("received_by_id", sa.Integer(), nullable=True),
        sa.Column("cancelled_by_id", sa.Integer(), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["from_location_id"], ["locations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["to_location_id"], ["locations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["dispatched_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["received_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["cancelled_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("idempotency_key", name="uq_stock_transfers_idempotency_key"),
        sa.CheckConstraint(f"status IN ({TRANSFER_STATUSES})", name="ck_stock_transfers_status"),
        sa.CheckConstraint("from_location_id <> to_location_id", name="ck_stock_transfers_locations"),
        sa.CheckConstraint(
            "status <> 'draft' OR (dispatched_at IS NULL AND received_at IS NULL AND cancelled_at IS NULL)",
            name="ck_stock_transfers_draft",
        ),
        sa.CheckConstraint(
            "status <> 'dispatched' OR (dispatched_at IS NOT NULL AND received_at IS NULL)",
            name="ck_stock_transfers_dispatched",
        ),
        sa.CheckConstraint(
            "status <> 'received' OR (dispatched_at IS NOT NULL AND received_at IS NOT NULL)",
            name="ck_stock_transfers_received",
        ),
        sa.CheckConstraint(
            "status <> 'cancelled' OR (cancelled_at IS NOT NULL AND dispatched_at IS NULL)",
            name="ck_stock_transfers_cancelled",
        ),
    )
    op.create_index("ix_stock_transfers_status_created", "stock_transfers", ["status", "created_at"])

    op.create_table(
        "stock_transfer_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("transfer_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("variant_id", sa.Integer(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["transfer_id"], ["stock_transfers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        _variant_fk("stock_transfer_items"),
        sa.CheckConstraint("quantity > 0", name="ck_stock_transfer_items_quantity"),
    )
    op.create_index(
        "uq_stock_transfer_items_product_item", "stock_transfer_items", ["transfer_id", "product_id"], unique=True,
        postgresql_where=sa.text("variant_id IS NULL"),
    )
    op.create_index(
        "uq_stock_transfer_items_variant_item", "stock_transfer_items", ["transfer_id", "variant_id"], unique=True,
        postgresql_where=sa.text("variant_id IS NOT NULL"),
    )
    op.create_index("ix_stock_transfer_items_product_id", "stock_transfer_items", ["product_id"])

    op.create_table(
        "stock_movements",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("variant_id", sa.Integer(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("reason", sa.String(300), nullable=True),
        sa.Column("reference", sa.String(100), nullable=True),
        sa.Column("transfer_id", sa.Integer(), nullable=True),
        sa.Column("idempotency_key", sa.String(80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["location_id"], ["locations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["transfer_id"], ["stock_transfers.id"], ondelete="RESTRICT"),
        _variant_fk("stock_movements"),
        sa.UniqueConstraint("idempotency_key", name="uq_stock_movements_idempotency_key"),
        sa.CheckConstraint(f"kind IN ({MOVEMENT_KINDS})", name="ck_stock_movements_kind"),
        sa.CheckConstraint(MOVEMENT_SIGN_RULE, name="ck_stock_movements_sign"),
        sa.CheckConstraint(MOVEMENT_TRANSFER_RULE, name="ck_stock_movements_transfer"),
        sa.CheckConstraint("balance_after >= 0", name="ck_stock_movements_balance_after"),
    )
    op.create_index("ix_stock_movements_created_at", "stock_movements", ["created_at"])
    op.create_index("ix_stock_movements_location_created", "stock_movements", ["location_id", "created_at"])
    op.create_index("ix_stock_movements_product_created", "stock_movements", ["product_id", "created_at"])
    op.create_index("ix_stock_movements_variant_id", "stock_movements", ["variant_id"])
    op.create_index("ix_stock_movements_actor_created", "stock_movements", ["actor_id", "created_at"])
    op.create_index("ix_stock_movements_transfer_id", "stock_movements", ["transfer_id"])

    # The ledger is append-only: corrections are new, compensating movements.
    op.execute(
        """
        CREATE FUNCTION stock_movements_append_only() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'stock_movements is append-only; record a compensating movement instead'
                USING ERRCODE = 'restrict_violation';
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        "CREATE TRIGGER trg_stock_movements_append_only BEFORE UPDATE OR DELETE ON stock_movements "
        "FOR EACH ROW EXECUTE FUNCTION stock_movements_append_only()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_stock_movements_append_only ON stock_movements")
    op.execute("DROP FUNCTION IF EXISTS stock_movements_append_only()")
    op.drop_table("stock_movements")
    op.drop_table("stock_transfer_items")
    op.drop_table("stock_transfers")
    op.drop_table("inventory_balances")
    op.drop_table("worker_locations")
    op.drop_table("locations")
    op.drop_constraint("uq_product_variants_id_product", "product_variants", type_="unique")
