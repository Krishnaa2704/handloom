"""String enums shared by models, schemas and services."""
from enum import StrEnum


class RoleName(StrEnum):
    ADMIN = "admin"
    WORKER = "worker"
    # Self-registered shoppers. Stored in `customers`, never in `user_roles`, so
    # signing up can't grant staff access. Customer routes use
    # `app.core.customer_auth`; staff routes use `app.core.security`.
    CUSTOMER = "customer"


class ProductStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    CHANGES_REQUESTED = "changes_requested"
    APPROVED = "approved"
    PUBLISHED = "published"
    REJECTED = "rejected"
    ARCHIVED = "archived"


class Availability(StrEnum):
    IN_STOCK = "in_stock"
    MADE_TO_ORDER = "made_to_order"
    OUT_OF_STOCK = "out_of_stock"


class ImageKind(StrEnum):
    ORIGINAL = "original"
    AI_GENERATED = "ai_generated"


class ImageStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ReviewAction(StrEnum):
    CREATED = "created"
    SUBMITTED = "submitted"
    REVIEW_STARTED = "review_started"
    CHANGES_REQUESTED = "changes_requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"
    UNPUBLISHED = "unpublished"
    ARCHIVED = "archived"
    RESTORED = "restored"
    REOPENED = "reopened"
    COMMENT = "comment"


class AIJobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class EnquiryChannel(StrEnum):
    FORM = "form"
    WHATSAPP = "whatsapp"


class EnquiryStatus(StrEnum):
    # WhatsApp: the customer clicked through. We can't know a message was sent.
    INITIATED = "initiated"
    # Website form submitted (or a WhatsApp chat confirmed by staff).
    NEW = "new"
    CONTACTED = "contacted"
    QUOTED = "quoted"
    CONVERTED = "converted"
    CLOSED = "closed"
    SPAM = "spam"


class EnquiryType(StrEnum):
    RETAIL = "retail"
    WHOLESALE = "wholesale"


class DeletionRequestStatus(StrEnum):
    PENDING = "pending"
    HANDLED = "handled"


def values(enum_cls) -> str:
    """SQL literal list for CHECK constraints."""
    return ", ".join(f"'{m.value}'" for m in enum_cls)


# ---------------- inventory ----------------
class LocationKind(StrEnum):
    SHOP = "shop"
    WAREHOUSE = "warehouse"


class MovementKind(StrEnum):
    RECEIPT = "receipt"
    SALE_RETAIL = "sale_retail"
    SALE_BULK = "sale_bulk"
    RETURN = "return"
    DAMAGE = "damage"
    ADJUSTMENT = "adjustment"
    TRANSFER_OUT = "transfer_out"
    TRANSFER_IN = "transfer_in"
    OPENING_COUNT = "opening_count"


class TransferStatus(StrEnum):
    DRAFT = "draft"
    DISPATCHED = "dispatched"
    RECEIVED = "received"
    CANCELLED = "cancelled"


class AvailabilityState(StrEnum):
    """What customers see. Derived from stock balances; never a count."""

    AVAILABLE = "available"
    LIMITED = "limited"
    CONFIRM = "confirm"
    SOLD_OUT = "sold_out"


class SoldOutPolicy(StrEnum):
    SHOW = "show"
    DEMOTE = "demote"
    HIDE = "hide"
