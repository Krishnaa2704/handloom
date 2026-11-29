from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.enums import ReviewAction, values
from ..database import Base
from .user import User


class ProductReview(Base):
    """Review history for a product: every status change and every comment.

    This single table covers the spec's "product_reviews" and "approval_requests":
    submissions, review decisions, rejection reasons and worker replies.
    """

    __tablename__ = "product_reviews"
    __table_args__ = (
        CheckConstraint(f"action IN ({values(ReviewAction)})", name="ck_product_reviews_action"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(24))
    to_status: Mapped[str | None] = mapped_column(String(24))
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    author: Mapped[User | None] = relationship(lazy="joined")
