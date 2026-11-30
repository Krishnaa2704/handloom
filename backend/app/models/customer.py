"""Optional storefront accounts for shoppers.

Customers are kept apart from staff: staff are `users` with roles that an admin
grants, customers are created here on their first sign-in. The same Firebase
login can have both records, and neither one grants anything in the other area.
"""
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.enums import DeletionRequestStatus, values
from ..database import Base
from .base import TimestampMixin
from .user import User


class Customer(TimestampMixin, Base):
    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("firebase_uid", name="uq_customers_firebase_uid"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    firebase_uid: Mapped[str] = mapped_column(String(128), nullable=False)
    # Copied from the sign-in token so staff can see who the account belongs to.
    # Never used to link enquiries or other records.
    email: Mapped[str | None] = mapped_column(String(255), index=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    profile: Mapped["CustomerProfile"] = relationship(
        back_populates="customer", cascade="all, delete-orphan", lazy="joined"
    )


class CustomerProfile(TimestampMixin, Base):
    __tablename__ = "customer_profiles"

    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), primary_key=True)
    full_name: Mapped[str | None] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(32))
    city: Mapped[str | None] = mapped_column(String(120))
    # Promotional messages only. Replies to the customer's own enquiries never depend on it.
    marketing_consent: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    # When the customer last made the choice above (gave or withdrew consent); null until they choose.
    marketing_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    customer: Mapped[Customer] = relationship(back_populates="profile")


class CustomerWishlistItem(Base):
    __tablename__ = "customer_wishlist_items"

    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CustomerDeletionRequest(Base):
    """A customer asked for their account and data to be deleted. Staff carry it out and mark it handled."""

    __tablename__ = "customer_deletion_requests"
    __table_args__ = (
        CheckConstraint(f"status IN ({values(DeletionRequestStatus)})", name="ck_customer_deletion_requests_status"),
        CheckConstraint("status = 'pending' OR handled_at IS NOT NULL", name="ck_customer_deletion_requests_handled_at"),
        # At most one open request per customer; asking again returns the open one.
        Index(
            "uq_customer_deletion_requests_pending", "customer_id", unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(
        String(12), default=DeletionRequestStatus.PENDING.value,
        server_default=DeletionRequestStatus.PENDING.value, nullable=False,
    )
    reason: Mapped[str | None] = mapped_column(Text)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    handled_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    handling_note: Mapped[str | None] = mapped_column(Text)

    handled_by: Mapped[User | None] = relationship(lazy="joined")
