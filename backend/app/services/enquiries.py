"""Customer enquiries (form and WhatsApp) and newsletter sign-ups."""
import secrets
from datetime import date
from urllib.parse import quote

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, object_session

from ..core import audit
from ..core.enums import EnquiryChannel, EnquiryStatus, EnquiryType, ProductStatus as S
from ..core.errors import AppError, not_found
from ..core.security import CurrentUser
from ..models import Enquiry, EnquiryItem, NewsletterSubscriber, Product, ProductVariant
from ..schemas.engagement import EnquiryCreate, EnquiryUpdate


REFERENCE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"  # no 0/O/1/I to avoid misreading


def _money(v) -> str:
    return f"₹{float(v):,.0f}"


def new_reference(db: Session) -> str:
    while True:
        ref = "HL-" + "".join(secrets.choice(REFERENCE_ALPHABET) for _ in range(6))
        if db.scalar(select(Enquiry.id).where(Enquiry.reference == ref)) is None:
            return ref


def find_by_idempotency_key(db: Session, key: str | None) -> Enquiry | None:
    return db.scalar(select(Enquiry).where(Enquiry.idempotency_key == key)) if key else None


def whatsapp_url(e: Enquiry) -> str:
    """Pre-filled chat text. Holds product details and the reference only, never contact details."""
    heading = "Hello Handlooms, I'd like a wholesale quotation for:" if e.enquiry_type == EnquiryType.WHOLESALE \
        else "Hello Handlooms, I'd like to know more about:"
    lines = [
        f"• {i.product_name}{' (' + i.variant_name + ')' if i.variant_name else ''} – {i.product_sku} – "
        f"{i.price_at_enquiry}{f' × {i.quantity}' if i.quantity > 1 else ''}"
        for i in e.items
    ]
    text = heading + "\n" + "\n".join(lines) if lines else "Hello Handlooms,"
    if e.message:
        text += f"\n\n{e.message}"
    text += f"\n\nReference: {e.reference}"
    from .site_settings import whatsapp_contact

    number, _ = whatsapp_contact(object_session(e))
    return f"https://wa.me/{number}?text={quote(text)}"


def create_enquiry(db: Session, data: EnquiryCreate, customer_id: int | None = None) -> tuple[Enquiry, str | None, bool]:
    """Returns (enquiry, whatsapp_url, created). created is False for a repeated idempotency key.

    customer_id comes only from a verified customer sign-in; a replayed key never re-links an enquiry.
    """
    existing = find_by_idempotency_key(db, data.idempotency_key)
    if existing is not None:
        return existing, whatsapp_url(existing) if existing.channel == EnquiryChannel.WHATSAPP else None, False

    ids = list(dict.fromkeys(i.product_id for i in data.items))
    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(ids), Product.status == S.PUBLISHED.value))} if ids else {}
    missing = [pid for pid in ids if pid not in products]
    if missing:
        raise AppError(422, "unavailable_products", "Some sarees in your list are no longer available", {"product_ids": missing})

    e = Enquiry(
        reference=new_reference(db),
        idempotency_key=data.idempotency_key,
        enquiry_type=data.enquiry_type,
        business_name=(data.business_name or "").strip() or None,
        name=(data.name or "").strip() or None,
        email=str(data.email).lower() if data.email else None,
        phone=data.phone,
        city=data.city,
        message=(data.message or "").strip() or None,
        channel=data.channel,
        customer_id=customer_id,
        # Opening WhatsApp is not proof a message was sent; staff confirm it later.
        status=(EnquiryStatus.INITIATED if data.channel == EnquiryChannel.WHATSAPP else EnquiryStatus.NEW).value,
    )
    seen: set[tuple[int, int | None]] = set()
    for item in data.items:
        if (item.product_id, item.variant_id) in seen:
            raise AppError(422, "duplicate_item", "The same saree and option appears twice; change its quantity instead")
        seen.add((item.product_id, item.variant_id))
        p = products[item.product_id]
        variant = None
        if item.variant_id is not None:
            variant = db.get(ProductVariant, item.variant_id)
            if variant is None or variant.product_id != p.id:
                raise AppError(422, "invalid_variant", "That option doesn't belong to this saree")
        price = variant.price_override if variant and variant.price_override is not None else p.price
        e.items.append(
            EnquiryItem(
                product_id=p.id, variant_id=variant.id if variant else None, product_name=p.name,
                product_sku=p.sku, product_slug=p.slug, variant_name=variant.name if variant else None,
                quantity=item.quantity, price_at_enquiry=_money(price),
            )
        )
    db.add(e)
    try:
        db.flush()
    except IntegrityError:
        # Two identical requests raced; the other one won. Return its enquiry.
        db.rollback()
        winner = find_by_idempotency_key(db, data.idempotency_key)
        if winner is None:
            raise
        return winner, whatsapp_url(winner) if winner.channel == EnquiryChannel.WHATSAPP else None, False
    audit.record(db, actor_id=None, action="enquiry.create", entity_type="enquiry", entity_id=e.id,
                 details={"channel": e.channel, "type": e.enquiry_type, "items": len(e.items), "reference": e.reference,
                          "customer_linked": customer_id is not None})
    db.commit()
    db.refresh(e)
    return e, whatsapp_url(e) if e.channel == EnquiryChannel.WHATSAPP else None, True


def update_enquiry(db: Session, enquiry_id: int, data: EnquiryUpdate, actor: CurrentUser, request: Request) -> Enquiry:
    e = db.get(Enquiry, enquiry_id)
    if e is None:
        raise not_found("Enquiry")
    if data.quote_valid_until is not None and data.quote_valid_until < date.today():
        raise AppError(422, "quote_expired", "The quote validity date is in the past")
    if data.quoted_amount is not None:
        e.quoted_amount = data.quoted_amount
    if data.quote_valid_until is not None:
        e.quote_valid_until = data.quote_valid_until
    if data.status is not None:
        if data.status == EnquiryStatus.QUOTED and e.quoted_amount is None:
            raise AppError(422, "quote_required", "Enter the quoted amount before marking the enquiry as quoted")
        e.status = data.status
        e.handled_by_id = actor.id
    if data.staff_notes is not None:
        e.staff_notes = data.staff_notes.strip() or None
    audit.record(db, actor_id=actor.id, action="enquiry.update", entity_type="enquiry", entity_id=e.id,
                 details=data.model_dump(mode="json", exclude_none=True), request=request)
    db.commit()
    db.refresh(e)
    return e


def subscribe(db: Session, email: str) -> None:
    email = email.lower()
    sub = db.scalar(select(NewsletterSubscriber).where(NewsletterSubscriber.email == email))
    if sub is None:
        db.add(NewsletterSubscriber(email=email))
    else:
        sub.is_active = True
    db.commit()
