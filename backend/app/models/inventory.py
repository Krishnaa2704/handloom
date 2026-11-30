"""Location-aware inventory: locations, balances, an immutable movement ledger and transfers.

A *stock item* is a product variant when the product has variants, otherwise the
product itself (`variant_id` NULL). Balances hold one row per item and location.
Balances change only through `app/services/inventory.py`, which writes the matching
`stock_movements` row in the same transaction. Movements are never updated or
deleted (a database trigger enforces this); corrections are compensating movements.
"""
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.enums import LocationKind, MovementKind, TransferStatus, values
from ..database import Base
from .base import TimestampMixin
from .user import User

# Sign of a movement's quantity is fixed by its kind. Opening counts record the
# difference between the counted and the recorded quantity, which may be zero.
MOVEMENT_SIGN_RULE = (
    "(kind IN ('receipt', 'return', 'transfer_in') AND quantity > 0) OR "
    "(kind IN ('sale_retail', 'sale_bulk', 'damage', 'transfer_out') AND quantity < 0) OR "
    "(kind = 'adjustment' AND quantity <> 0) OR "
    "(kind = 'opening_count')"
)
MOVEMENT_TRANSFER_RULE = "(kind IN ('transfer_out', 'transfer_in')) = (transfer_id IS NOT NULL)"


def _variant_fk(table: str) -> ForeignKeyConstraint:
    """The variant (when set) must belong to the row's product."""
    return ForeignKeyConstraint(
        ["variant_id", "product_id"],
        ["product_variants.id", "product_variants.product_id"],
        name=f"fk_{table}_variant_product",
        ondelete="RESTRICT",
    )


class Location(TimestampMixin, Base):
    __tablename__ = "locations"
    __table_args__ = (
        UniqueConstraint("code", name="uq_locations_code"),
        CheckConstraint(f"kind IN ({values(LocationKind)})", name="ck_locations_kind"),
        CheckConstraint("code = upper(code) AND length(code) >= 2", name="ck_locations_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"), nullable=False)


class WorkerLocation(Base):
    """Locations where a worker may record stock. `is_current` is the one they work at now."""

    __tablename__ = "worker_locations"
    __table_args__ = (
        Index("ix_worker_locations_location_id", "location_id"),
        Index("uq_worker_locations_current", "user_id", unique=True, postgresql_where=text("is_current")),
    )

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="CASCADE"), primary_key=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    assigned_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    location: Mapped[Location] = relationship(lazy="joined")
    user: Mapped[User] = relationship(foreign_keys=[user_id], lazy="joined")


class InventoryBalance(Base):
    __tablename__ = "inventory_balances"
    __table_args__ = (
        CheckConstraint("on_hand >= 0", name="ck_inventory_balances_on_hand"),
        CheckConstraint("in_transit >= 0", name="ck_inventory_balances_in_transit"),
        _variant_fk("inventory_balances"),
        # One row per item and location. Two partial indexes because variant_id is NULL
        # for products without variants (NULLs never conflict in a plain unique index).
        Index(
            "uq_inventory_balances_product_item", "location_id", "product_id",
            unique=True, postgresql_where=text("variant_id IS NULL"),
        ),
        Index(
            "uq_inventory_balances_variant_item", "location_id", "variant_id",
            unique=True, postgresql_where=text("variant_id IS NOT NULL"),
        ),
        Index("ix_inventory_balances_product_id", "product_id"),
        Index("ix_inventory_balances_variant_id", "variant_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="RESTRICT"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    variant_id: Mapped[int | None] = mapped_column(Integer)
    # Units physically at this location.
    on_hand: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    # Units dispatched to this location and not yet received. Not available anywhere.
    in_transit: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    location: Mapped[Location] = relationship(lazy="joined")


class StockTransfer(TimestampMixin, Base):
    """draft -> dispatched (left the source, in transit) -> received; or draft -> cancelled."""

    __tablename__ = "stock_transfers"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_stock_transfers_idempotency_key"),
        CheckConstraint(f"status IN ({values(TransferStatus)})", name="ck_stock_transfers_status"),
        CheckConstraint("from_location_id <> to_location_id", name="ck_stock_transfers_locations"),
        CheckConstraint(
            "status <> 'draft' OR (dispatched_at IS NULL AND received_at IS NULL AND cancelled_at IS NULL)",
            name="ck_stock_transfers_draft",
        ),
        CheckConstraint(
            "status <> 'dispatched' OR (dispatched_at IS NOT NULL AND received_at IS NULL)",
            name="ck_stock_transfers_dispatched",
        ),
        CheckConstraint(
            "status <> 'received' OR (dispatched_at IS NOT NULL AND received_at IS NOT NULL)",
            name="ck_stock_transfers_received",
        ),
        # Cancelling is only possible before dispatch.
        CheckConstraint(
            "status <> 'cancelled' OR (cancelled_at IS NOT NULL AND dispatched_at IS NULL)",
            name="ck_stock_transfers_cancelled",
        ),
        Index("ix_stock_transfers_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    from_location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="RESTRICT"), nullable=False)
    to_location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), default=TransferStatus.DRAFT.value, server_default=text("'draft'"), nullable=False
    )
    note: Mapped[str | None] = mapped_column(String(500))
    idempotency_key: Mapped[str | None] = mapped_column(String(80))
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    dispatched_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    received_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    cancelled_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    from_location: Mapped[Location] = relationship(foreign_keys=[from_location_id], lazy="joined")
    to_location: Mapped[Location] = relationship(foreign_keys=[to_location_id], lazy="joined")
    created_by: Mapped[User | None] = relationship(foreign_keys=[created_by_id], lazy="joined")
    dispatched_by: Mapped[User | None] = relationship(foreign_keys=[dispatched_by_id], lazy="joined")
    received_by: Mapped[User | None] = relationship(foreign_keys=[received_by_id], lazy="joined")
    cancelled_by: Mapped[User | None] = relationship(foreign_keys=[cancelled_by_id], lazy="joined")
    items: Mapped[list["StockTransferItem"]] = relationship(
        back_populates="transfer", cascade="all, delete-orphan", order_by="StockTransferItem.id", lazy="selectin"
    )

    @property
    def reference(self) -> str:
        return f"TR-{self.id:05d}"


class StockTransferItem(Base):
    __tablename__ = "stock_transfer_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_stock_transfer_items_quantity"),
        _variant_fk("stock_transfer_items"),
        Index(
            "uq_stock_transfer_items_product_item", "transfer_id", "product_id",
            unique=True, postgresql_where=text("variant_id IS NULL"),
        ),
        Index(
            "uq_stock_transfer_items_variant_item", "transfer_id", "variant_id",
            unique=True, postgresql_where=text("variant_id IS NOT NULL"),
        ),
        Index("ix_stock_transfer_items_product_id", "product_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transfer_id: Mapped[int] = mapped_column(ForeignKey("stock_transfers.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    variant_id: Mapped[int | None] = mapped_column(Integer)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    transfer: Mapped[StockTransfer] = relationship(back_populates="items")


class StockMovement(Base):
    """Immutable ledger line. `quantity` is the signed change to `on_hand` at `location_id`."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_stock_movements_idempotency_key"),
        CheckConstraint(f"kind IN ({values(MovementKind)})", name="ck_stock_movements_kind"),
        CheckConstraint(MOVEMENT_SIGN_RULE, name="ck_stock_movements_sign"),
        CheckConstraint(MOVEMENT_TRANSFER_RULE, name="ck_stock_movements_transfer"),
        CheckConstraint("balance_after >= 0", name="ck_stock_movements_balance_after"),
        _variant_fk("stock_movements"),
        Index("ix_stock_movements_created_at", "created_at"),
        Index("ix_stock_movements_location_created", "location_id", "created_at"),
        Index("ix_stock_movements_product_created", "product_id", "created_at"),
        Index("ix_stock_movements_variant_id", "variant_id"),
        Index("ix_stock_movements_actor_created", "actor_id", "created_at"),
        Index("ix_stock_movements_transfer_id", "transfer_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id", ondelete="RESTRICT"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    variant_id: Mapped[int | None] = mapped_column(Integer)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    # on_hand at this location right after this movement (written under the row lock).
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    reason: Mapped[str | None] = mapped_column(String(300))
    reference: Mapped[str | None] = mapped_column(String(100))
    transfer_id: Mapped[int | None] = mapped_column(ForeignKey("stock_transfers.id", ondelete="RESTRICT"))
    idempotency_key: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    location: Mapped[Location] = relationship(lazy="joined")
    actor: Mapped[User | None] = relationship(lazy="joined")
