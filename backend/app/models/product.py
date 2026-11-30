from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    func,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.enums import Availability, ImageKind, ImageStatus, ProductStatus, values
from ..database import Base
from .base import TimestampMixin
from .catalog import Category, Color, Material, Tag
from .user import User

product_tags = Table(
    "product_tags",
    Base.metadata,
    Column("product_id", ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)

product_secondary_colors = Table(
    "product_secondary_colors",
    Base.metadata,
    Column("product_id", ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
    Column("color_id", ForeignKey("colors.id", ondelete="CASCADE"), primary_key=True),
)


class Product(TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint(f"status IN ({values(ProductStatus)})", name="ck_products_status"),
        CheckConstraint(f"availability IN ({values(Availability)})", name="ck_products_availability"),
        CheckConstraint("price >= 0", name="ck_products_price_nonneg"),
        CheckConstraint(
            "compare_at_price IS NULL OR compare_at_price >= price", name="ck_products_compare_at"
        ),
        CheckConstraint("stock_quantity IS NULL OR stock_quantity >= 0", name="ck_products_stock"),
        Index("ix_products_status_published_at", "status", "published_at"),
        Index("ix_products_status_media_published_at", "status", "media_published_at"),
        UniqueConstraint("idempotency_key", name="uq_products_idempotency_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sku: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(220), unique=True, nullable=False)
    short_description: Mapped[str | None] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(24), default=ProductStatus.DRAFT.value, nullable=False, index=True
    )

    # Commercial
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, index=True)
    compare_at_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    availability: Mapped[str] = mapped_column(
        String(20), default=Availability.IN_STOCK.value, nullable=False
    )
    stock_quantity: Mapped[int | None] = mapped_column(Integer)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Classification
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), index=True
    )
    material_id: Mapped[int | None] = mapped_column(
        ForeignKey("materials.id", ondelete="SET NULL"), index=True
    )
    primary_color_id: Mapped[int | None] = mapped_column(
        ForeignKey("colors.id", ondelete="SET NULL"), index=True
    )
    pattern: Mapped[str | None] = mapped_column(String(120))
    occasion: Mapped[str | None] = mapped_column(String(120), index=True)
    region: Mapped[str | None] = mapped_column(String(120))
    search_keywords: Mapped[str | None] = mapped_column(String(500))

    # Saree specifics
    weave_type: Mapped[str | None] = mapped_column(String(120))
    border_type: Mapped[str | None] = mapped_column(String(160))
    pallu_details: Mapped[str | None] = mapped_column(String(300))
    zari_details: Mapped[str | None] = mapped_column(String(200))
    length_m: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    width_m: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    has_blouse_piece: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    blouse_description: Mapped[str | None] = mapped_column(String(300))
    care_instructions: Mapped[str | None] = mapped_column(Text)
    handloom_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    artisan_info: Mapped[str | None] = mapped_column(Text)

    # Workflow / audit
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    submitted_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When approved original photos last became public. Set on first publish and
    # bumped only when a new original photo is approved on a live product, so
    # price/stock/description edits never reorder freshness feeds.
    media_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Idempotency-Key of the request that created this draft (worker autosave retries).
    idempotency_key: Mapped[str | None] = mapped_column(String(64))

    category: Mapped[Category | None] = relationship(lazy="joined")
    material: Mapped[Material | None] = relationship(lazy="joined")
    primary_color: Mapped[Color | None] = relationship(lazy="joined")
    secondary_colors: Mapped[list[Color]] = relationship(
        secondary=product_secondary_colors, lazy="selectin"
    )
    tags: Mapped[list[Tag]] = relationship(secondary=product_tags, lazy="selectin")
    images: Mapped[list["ProductImage"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductImage.sort_order, ProductImage.id",
        lazy="selectin",
    )
    variants: Mapped[list["ProductVariant"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductVariant.sort_order, ProductVariant.id",
        lazy="selectin",
    )
    created_by: Mapped[User | None] = relationship(foreign_keys=[created_by_id], lazy="joined")
    submitted_by: Mapped[User | None] = relationship(foreign_keys=[submitted_by_id], lazy="joined")
    # Stock per location, used to derive the public availability state. Read-only here:
    # balances change only through app/services/inventory.py.
    inventory_balances: Mapped[list["InventoryBalance"]] = relationship(  # noqa: F821
        viewonly=True, lazy="selectin"
    )


class ProductImage(Base):
    __tablename__ = "product_images"
    __table_args__ = (
        CheckConstraint(f"kind IN ({values(ImageKind)})", name="ck_product_images_kind"),
        CheckConstraint(f"status IN ({values(ImageStatus)})", name="ck_product_images_status"),
        Index("ix_product_images_product_sort", "product_id", "sort_order"),
        Index("ix_product_images_product_checksum", "product_id", "checksum"),
        UniqueConstraint("product_id", "upload_key", name="uq_product_images_product_upload_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(20), default=ImageKind.ORIGINAL.value, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=ImageStatus.PENDING.value, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    thumb_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    # Private full-resolution copy (KEEP_ORIGINALS=true); never served publicly.
    original_key: Mapped[str | None] = mapped_column(String(255), unique=True)
    original_filename: Mapped[str | None] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(50), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    alt_text: Mapped[str | None] = mapped_column(String(300))
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Idempotency-Key sent with the upload, so a retried upload returns this image.
    upload_key: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    product: Mapped[Product] = relationship(back_populates="images")

    @property
    def stored_keys(self) -> list[str]:
        return [k for k in (self.storage_key, self.thumb_key, self.original_key) if k]


class ProductVariant(TimestampMixin, Base):
    __tablename__ = "product_variants"
    __table_args__ = (
        CheckConstraint(f"availability IN ({values(Availability)})", name="ck_variants_availability"),
        CheckConstraint("price_override IS NULL OR price_override >= 0", name="ck_variants_price"),
        # Lets stock tables require that a variant belongs to the row's product.
        UniqueConstraint("id", "product_id", name="uq_product_variants_id_product"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    sku: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    color_id: Mapped[int | None] = mapped_column(ForeignKey("colors.id", ondelete="SET NULL"))
    price_override: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    availability: Mapped[str] = mapped_column(
        String(20), default=Availability.IN_STOCK.value, nullable=False
    )
    image_id: Mapped[int | None] = mapped_column(
        ForeignKey("product_images.id", ondelete="SET NULL")
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    product: Mapped[Product] = relationship(back_populates="variants")
    color: Mapped[Color | None] = relationship(lazy="joined")
