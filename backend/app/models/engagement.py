from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.enums import EnquiryChannel, EnquiryStatus, values
from ..database import Base
from .base import TimestampMixin
from .user import User


class Enquiry(TimestampMixin, Base):
    __tablename__ = "enquiries"
    __table_args__ = (
        CheckConstraint(f"channel IN ({values(EnquiryChannel)})", name="ck_enquiries_channel"),
        CheckConstraint(f"status IN ({values(EnquiryStatus)})", name="ck_enquiries_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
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
    handled_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    items: Mapped[list["EnquiryItem"]] = relationship(
        back_populates="enquiry", cascade="all, delete-orphan", lazy="selectin"
    )
    handled_by: Mapped[User | None] = relationship(lazy="joined")


class EnquiryItem(Base):
    __tablename__ = "enquiry_items"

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
