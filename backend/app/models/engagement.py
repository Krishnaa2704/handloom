from datetime import datetime

from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.enums import EnquiryChannel, EnquiryStatus, EnquiryType, values
from ..database import Base
from .base import TimestampMixin
from .user import User


class Enquiry(TimestampMixin, Base):
    __tablename__ = "enquiries"
    __table_args__ = (
        CheckConstraint(f"channel IN ({values(EnquiryChannel)})", name="ck_enquiries_channel"),
        CheckConstraint(f"status IN ({values(EnquiryStatus)})", name="ck_enquiries_status"),
        CheckConstraint(f"enquiry_type IN ({values(EnquiryType)})", name="ck_enquiries_type"),
        CheckConstraint("quoted_amount IS NULL OR quoted_amount >= 0", name="ck_enquiries_quote_nonneg"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Customer-facing reference. Random so enquiry volumes and IDs can't be guessed.
    reference: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    # Client-generated key: retries and double-taps return the same enquiry.
    idempotency_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    enquiry_type: Mapped[str] = mapped_column(
        String(12), default=EnquiryType.RETAIL.value, nullable=False, index=True
    )
    business_name: Mapped[str | None] = mapped_column(String(160))
    name: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(32))
    city: Mapped[str | None] = mapped_column(String(120))
    message: Mapped[str | None] = mapped_column(Text)
    channel: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default=EnquiryStatus.NEW.value, nullable=False, index=True
    )
    staff_notes: Mapped[str | None] = mapped_column(Text)
    # Private quotation (wholesale or retail). Not an order and not a stock reservation.
    quoted_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    quote_valid_until: Mapped[date | None] = mapped_column(Date)
    handled_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # Set only when the enquiry was sent while signed in to a customer account. Guest
    # enquiries are never linked later by email or phone, which nobody has verified.
    customer_id: Mapped[int | None] = mapped_column(
        ForeignKey("customers.id", ondelete="SET NULL", name="fk_enquiries_customer_id_customers"), index=True
    )

    items: Mapped[list["EnquiryItem"]] = relationship(
        back_populates="enquiry", cascade="all, delete-orphan", lazy="selectin"
    )
    handled_by: Mapped[User | None] = relationship(lazy="joined")


class EnquiryItem(Base):
    __tablename__ = "enquiry_items"
    __table_args__ = (CheckConstraint("quantity >= 1", name="ck_enquiry_items_quantity"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enquiry_id: Mapped[int] = mapped_column(
        ForeignKey("enquiries.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"))
    variant_id: Mapped[int | None] = mapped_column(
        ForeignKey("product_variants.id", ondelete="SET NULL")
    )
    # Snapshots so the lead still reads correctly if the product changes later.
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    product_sku: Mapped[str] = mapped_column(String(64), nullable=False)
    product_slug: Mapped[str] = mapped_column(String(220), nullable=False)
    variant_name: Mapped[str | None] = mapped_column(String(120))
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    price_at_enquiry: Mapped[str] = mapped_column(String(20), nullable=False)

    enquiry: Mapped[Enquiry] = relationship(back_populates="items")


class NewsletterSubscriber(Base):
    __tablename__ = "newsletter_subscribers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
