"""Customer enquiries (form and WhatsApp) and newsletter sign-ups."""
from urllib.parse import quote

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import audit
from ..core.config import get_settings
from ..core.enums import ProductStatus as S
from ..core.errors import AppError, not_found
from ..core.security import CurrentUser
from ..models import Enquiry, EnquiryItem, NewsletterSubscriber, Product, ProductVariant
from ..schemas.engagement import EnquiryCreate, EnquiryUpdate


def _money(v) -> str:
    return f"₹{float(v):,.0f}"


def create_enquiry(db: Session, data: EnquiryCreate) -> tuple[Enquiry, str | None]:
    ids = list(dict.fromkeys(i.product_id for i in data.items))
    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(ids), Product.status == S.PUBLISHED.value))} if ids else {}
    missing = [pid for pid in ids if pid not in products]
    if missing:
        raise AppError(422, "unavailable_products", "Some sarees in your list are no longer available", {"product_ids": missing})

    e = Enquiry(
        name=(data.name or "").strip() or None,
        email=str(data.email).lower() if data.email else None,
        phone=data.phone,
        city=data.city,
        message=(data.message or "").strip() or None,
        channel=data.channel,
    )
    lines = []
    for item in data.items:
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
                price_at_enquiry=_money(price),
            )
        )
        lines.append(f"• {p.name}{' (' + variant.name + ')' if variant else ''} – {p.sku} – {_money(price)}")
    db.add(e)
    db.flush()
    audit.record(db, actor_id=None, action="enquiry.create", entity_type="enquiry", entity_id=e.id,
                 details={"channel": e.channel, "items": len(e.items)})
    db.commit()
    db.refresh(e)

    whatsapp_url = None
    if data.channel == "whatsapp":
        text = "Hello Handlooms, I'd like to know more about:\n" + "\n".join(lines) if lines else "Hello Handlooms,"
        if e.message:
            text += f"\n\n{e.message}"
        text += f"\n\nReference: ENQ-{e.id}"
        whatsapp_url = f"https://wa.me/{get_settings().whatsapp_number}?text={quote(text)}"
    return e, whatsapp_url


def update_enquiry(db: Session, enquiry_id: int, data: EnquiryUpdate, actor: CurrentUser, request: Request) -> Enquiry:
    e = db.get(Enquiry, enquiry_id)
    if e is None:
        raise not_found("Enquiry")
    if data.status is not None:
        e.status = data.status
        e.handled_by_id = actor.id
    if data.staff_notes is not None:
        e.staff_notes = data.staff_notes.strip() or None
    audit.record(db, actor_id=actor.id, action="enquiry.update", entity_type="enquiry", entity_id=e.id,
                 details=data.model_dump(exclude_none=True), request=request)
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
