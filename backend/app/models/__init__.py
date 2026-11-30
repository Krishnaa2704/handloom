"""Import every model so Alembic and SQLAlchemy see the full schema."""
from .ai import AIGenerationJob, AIGenerationOutput
from .audit import AuditLog
from .catalog import Category, Color, Material, Tag
from .engagement import Enquiry, EnquiryItem, NewsletterSubscriber
from .inventory import (
    InventoryBalance,
    Location,
    StockMovement,
    StockTransfer,
    StockTransferItem,
    WorkerLocation,
)
from .product import Product, ProductImage, ProductVariant, product_secondary_colors, product_tags
from .user import Role, User, user_roles
from .workflow import ProductReview

__all__ = [
    "AIGenerationJob",
    "AIGenerationOutput",
    "AuditLog",
    "Category",
    "Color",
    "Enquiry",
    "EnquiryItem",
    "InventoryBalance",
    "Location",
    "Material",
    "NewsletterSubscriber",
    "Product",
    "ProductImage",
    "ProductReview",
    "ProductVariant",
    "Role",
    "StockMovement",
    "StockTransfer",
    "StockTransferItem",
    "Tag",
    "User",
    "WorkerLocation",
    "product_secondary_colors",
    "product_tags",
    "user_roles",
]
