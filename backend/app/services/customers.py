"""Customer accounts: created on first sign-in; profile, synced wishlist, own enquiries and privacy requests.

Nothing here reads or writes staff records or roles. A customer is identified
only by their Firebase login; email addresses and phone numbers are never used
to find or link records, because nobody has verified them.
"""
from datetime import datetime, timedelta, timezone

from fastapi import Request
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from ..core import audit
from ..core.enums import DeletionRequestStatus, EnquiryStatus, ProductStatus as S
from ..core.errors import AppError, not_found
from ..core.firebase import VerifiedToken
from ..core.ratelimit import client_ip, limiter
from ..core.security import CurrentUser
from ..models import (
    Customer,
    CustomerDeletionRequest,
    CustomerProfile,
    CustomerWishlistItem,
    Enquiry,
    Product,
)
from ..schemas.customer import (
    WISHLIST_MAX,
    AdminCustomerOut,
    AdminDeletionRequestOut,
    CustomerExport,
    CustomerProfileOut,
    CustomerProfileUpdate,
    DeletionRequestOut,
    ExportAccount,
    ExportEnquiry,
    ExportProfile,
    ExportWishlistItem,
    MyEnquiryItemOut,
    MyEnquiryOut,
    WishlistOut,
)
from .serializers import product_card

SEEN_EVERY = timedelta(minutes=5)
# New accounts per client IP per hour. Firebase limits sign-ups too; this only stops
# one source from filling the customer list. Generous because mobile networks share IPs.
SIGNUPS_PER_IP_PER_HOUR = 30
PENDING = DeletionRequestStatus.PENDING.value


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _email(token: VerifiedToken) -> str | None:
    e = (token.email or "").strip().lower()
    return e[:255] or None


def _by_uid(db: Session, uid: str) -> Customer | None:
    return db.scalar(select(Customer).where(Customer.firebase_uid == uid))


# ---------------- sign-in ----------------
def provision(db: Session, token: VerifiedToken, request: Request | None = None) -> Customer:
    """The customer for this login, created on first sign-in. Safe when two first requests race."""
    now = _now()
    customer = _by_uid(db, token.uid)
    if customer is None:
        if request is not None:
            limiter.check(f"customer-signup:{client_ip(request)}", SIGNUPS_PER_IP_PER_HOUR, 3600)
        new_id = db.scalar(
            pg_insert(Customer)
            .values(firebase_uid=token.uid, email=_email(token), email_verified=bool(token.email_verified),
                    last_seen_at=now)
            .on_conflict_do_nothing(index_elements=["firebase_uid"])
            .returning(Customer.id)
        )
        if new_id is not None:  # otherwise a parallel request created it first
            name = " ".join(str(token.claims.get("name") or "").split())[:120] or None
            db.add(CustomerProfile(customer_id=new_id, full_name=name))
            audit.record(db, actor_id=None, action="customer.register", entity_type="customer", entity_id=new_id,
                         details={"email_verified": bool(token.email_verified)}, request=request)
        db.commit()
        customer = _by_uid(db, token.uid)
        assert customer is not None
        return customer

    # Keep the contact email in step with the login (it can change in Firebase).
    changed = False
    email, verified = _email(token), bool(token.email_verified)
    if customer.email != email or customer.email_verified != verified:
        customer.email, customer.email_verified = email, verified
        changed = True
    if customer.last_seen_at is None or now - customer.last_seen_at > SEEN_EVERY:
        customer.last_seen_at = now
        changed = True
    if customer.profile is None:  # defensive: every customer is created with a profile
        customer.profile = CustomerProfile(customer_id=customer.id)
        changed = True
    if changed:
        db.commit()
    return customer


# ---------------- profile ----------------
def pending_request(db: Session, customer_id: int) -> CustomerDeletionRequest | None:
    return db.scalar(select(CustomerDeletionRequest).where(
        CustomerDeletionRequest.customer_id == customer_id, CustomerDeletionRequest.status == PENDING))


def profile_out(db: Session, c: Customer) -> CustomerProfileOut:
    p = c.profile
    pending = pending_request(db, c.id)
    return CustomerProfileOut(
        email=c.email, email_verified=c.email_verified, full_name=p.full_name, phone=p.phone, city=p.city,
        marketing_consent=p.marketing_consent, marketing_consent_at=p.marketing_consent_at, joined_at=c.created_at,
        deletion_requested_at=pending.requested_at if pending else None,
    )


def update_profile(db: Session, c: Customer, data: CustomerProfileUpdate, request: Request) -> Customer:
    p = c.profile
    sent = data.model_fields_set
    changed = [f for f in ("full_name", "phone", "city") if f in sent and getattr(data, f) != getattr(p, f)]
    for f in changed:
        setattr(p, f, getattr(data, f))
    if changed:
        # Field names only: the audit log must not become a second copy of personal details.
        audit.record(db, actor_id=None, action="customer.profile_update", entity_type="customer", entity_id=c.id,
                     details={"fields": changed}, request=request)
    if data.marketing_consent is not None and data.marketing_consent != p.marketing_consent:
        p.marketing_consent = data.marketing_consent
        p.marketing_consent_at = _now()
        audit.record(db, actor_id=None, action="customer.marketing_consent", entity_type="customer", entity_id=c.id,
                     details={"marketing_consent": data.marketing_consent}, request=request)
    db.commit()
    db.refresh(p)
    return c


# ---------------- wishlist ----------------
def wishlist(db: Session, customer_id: int) -> WishlistOut:
    rows = db.scalars(
        select(Product)
        .join(CustomerWishlistItem, CustomerWishlistItem.product_id == Product.id)
        .where(CustomerWishlistItem.customer_id == customer_id, Product.status == S.PUBLISHED.value)
        .order_by(CustomerWishlistItem.created_at.desc(), Product.id.desc())
    ).unique().all()
    return WishlistOut(product_ids=[p.id for p in rows], items=[product_card(p) for p in rows])


def merge_wishlist(db: Session, c: Customer, product_ids: list[int]) -> WishlistOut:
    """Add the browser's sarees to the account's list. Nothing is removed; unknown or
    unpublished sarees are skipped, so nobody can save (or probe for) hidden listings."""
    ids = list(dict.fromkeys(product_ids))
    saved = set(db.scalars(select(CustomerWishlistItem.product_id).where(CustomerWishlistItem.customer_id == c.id)))
    candidates = [i for i in ids if i not in saved]
    if candidates:
        published = set(db.scalars(select(Product.id).where(Product.id.in_(candidates),
                                                            Product.status == S.PUBLISHED.value)))
        new = [i for i in candidates if i in published]
        if len(saved) + len(new) > WISHLIST_MAX:
            raise AppError(422, "wishlist_full",
                           f"Your wishlist can hold up to {WISHLIST_MAX} sarees. Remove some to save more.")
        if new:
            # Keep the browser's order: the first id is the most recently saved.
            now = _now()
            rows = [{"customer_id": c.id, "product_id": pid, "created_at": now - timedelta(milliseconds=n)}
                    for n, pid in enumerate(new)]
            db.execute(pg_insert(CustomerWishlistItem).values(rows).on_conflict_do_nothing())
            db.commit()
    return wishlist(db, c.id)


def remove_from_wishlist(db: Session, c: Customer, product_id: int) -> WishlistOut:
    db.execute(delete(CustomerWishlistItem).where(CustomerWishlistItem.customer_id == c.id,
                                                  CustomerWishlistItem.product_id == product_id))
    db.commit()
    return wishlist(db, c.id)


# ---------------- enquiries ----------------
def _customer_status(status: str) -> str:
    # Staff triage labels stay internal; the customer sees their enquiry as closed.
    return EnquiryStatus.CLOSED.value if status == EnquiryStatus.SPAM else status


def _items_out(e: Enquiry, available: set[int]) -> list[MyEnquiryItemOut]:
    return [
        MyEnquiryItemOut(
            product_name=i.product_name, product_sku=i.product_sku, product_slug=i.product_slug,
            variant_name=i.variant_name, quantity=i.quantity, price_at_enquiry=i.price_at_enquiry,
            product_available=i.product_id in available,
        )
        for i in e.items
    ]


def _available(db: Session, enquiries: list[Enquiry]) -> set[int]:
    ids = {i.product_id for e in enquiries for i in e.items if i.product_id is not None}
    if not ids:
        return set()
    return set(db.scalars(select(Product.id).where(Product.id.in_(ids), Product.status == S.PUBLISHED.value)))


def _own_enquiries(customer_id: int):
    return select(Enquiry).where(Enquiry.customer_id == customer_id)


def my_enquiries(db: Session, c: Customer, page: int, page_size: int) -> tuple[list[MyEnquiryOut], int]:
    stmt = _own_enquiries(c.id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Enquiry.created_at.desc(), Enquiry.id.desc())
                      .limit(page_size).offset((page - 1) * page_size)).unique().all()
    available = _available(db, list(rows))
    return [
        MyEnquiryOut(reference=e.reference, enquiry_type=e.enquiry_type, channel=e.channel,
                     status=_customer_status(e.status), message=e.message, created_at=e.created_at,
                     items=_items_out(e, available))
        for e in rows
    ], int(total)


# ---------------- privacy ----------------
def _request_out(r: CustomerDeletionRequest) -> DeletionRequestOut:
    return DeletionRequestOut(status=r.status, requested_at=r.requested_at, handled_at=r.handled_at)


def export(db: Session, c: Customer) -> CustomerExport:
    """Everything the account holds about the customer. Staff notes and internal fields are not included."""
    p = c.profile
    saved = db.execute(
        select(Product, CustomerWishlistItem.created_at)
        .join(CustomerWishlistItem, CustomerWishlistItem.product_id == Product.id)
        .where(CustomerWishlistItem.customer_id == c.id, Product.status == S.PUBLISHED.value)
        .order_by(CustomerWishlistItem.created_at.desc())
    ).unique().all()
    enquiries = list(db.scalars(_own_enquiries(c.id).order_by(Enquiry.created_at.desc(), Enquiry.id.desc())).unique())
    available = _available(db, enquiries)
    requests = db.scalars(select(CustomerDeletionRequest).where(CustomerDeletionRequest.customer_id == c.id)
                          .order_by(CustomerDeletionRequest.requested_at.desc())).unique().all()
    return CustomerExport(
        exported_at=_now(),
        account=ExportAccount(email=c.email, email_verified=c.email_verified, joined_at=c.created_at,
                              last_seen_at=c.last_seen_at),
        profile=ExportProfile(full_name=p.full_name, phone=p.phone, city=p.city, marketing_consent=p.marketing_consent,
                              marketing_consent_at=p.marketing_consent_at, updated_at=p.updated_at),
        wishlist=[ExportWishlistItem(product_id=prod.id, name=prod.name, slug=prod.slug, added_at=added)
                  for prod, added in saved],
        enquiries=[
            ExportEnquiry(reference=e.reference, enquiry_type=e.enquiry_type, channel=e.channel,
                          status=_customer_status(e.status), created_at=e.created_at, name=e.name, email=e.email,
                          phone=e.phone, city=e.city, business_name=e.business_name, message=e.message,
                          items=_items_out(e, available))
            for e in enquiries
        ],
        deletion_requests=[_request_out(r) for r in requests],
    )


def request_deletion(db: Session, c: Customer, reason: str | None, request: Request) -> tuple[DeletionRequestOut, bool]:
    """Record the request for staff (no data is deleted here). Returns (request, created)."""
    existing = pending_request(db, c.id)
    if existing is not None:
        return _request_out(existing), False
    r = CustomerDeletionRequest(customer_id=c.id, reason=(reason or "").strip() or None)
    db.add(r)
    try:
        db.flush()
    except IntegrityError:  # a parallel request recorded it first
        db.rollback()
        existing = pending_request(db, c.id)
        if existing is None:
            raise
        return _request_out(existing), False
    audit.record(db, actor_id=None, action="customer.delete_request", entity_type="customer", entity_id=c.id,
                 details={"request_id": r.id}, request=request)
    db.commit()
    db.refresh(r)
    return _request_out(r), True


# ---------------- admin ----------------
def admin_list(db: Session, q: str | None, pending_only: bool, page: int, page_size: int) -> tuple[list[AdminCustomerOut], int]:
    pending = aliased(CustomerDeletionRequest)
    enquiry_count = (select(func.count(Enquiry.id)).where(Enquiry.customer_id == Customer.id)
                     .correlate(Customer).scalar_subquery())
    stmt = (
        select(Customer, CustomerProfile, pending, enquiry_count.label("enquiry_count"))
        .join(CustomerProfile, CustomerProfile.customer_id == Customer.id)
        .outerjoin(pending, and_(pending.customer_id == Customer.id, pending.status == PENDING))
    )
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Customer.email.ilike(like), CustomerProfile.full_name.ilike(like),
                              CustomerProfile.phone.ilike(like)))
    if pending_only:
        stmt = stmt.where(pending.id.is_not(None))
    total = db.scalar(select(func.count()).select_from(stmt.with_only_columns(Customer.id).subquery())) or 0
    rows = db.execute(stmt.order_by(Customer.created_at.desc(), Customer.id.desc())
                      .limit(page_size).offset((page - 1) * page_size)).unique().all()
    out = [
        AdminCustomerOut(
            id=c.id, email=c.email, email_verified=c.email_verified, full_name=p.full_name, phone=p.phone,
            city=p.city, marketing_consent=p.marketing_consent, marketing_consent_at=p.marketing_consent_at,
            joined_at=c.created_at, last_seen_at=c.last_seen_at, enquiry_count=int(count or 0),
            pending_deletion_request=AdminDeletionRequestOut(id=r.id, requested_at=r.requested_at, reason=r.reason)
            if r is not None else None,
        )
        for c, p, r, count in rows
    ]
    return out, int(total)


def count_pending_requests(db: Session) -> int:
    return db.scalar(select(func.count(CustomerDeletionRequest.id)).where(CustomerDeletionRequest.status == PENDING)) or 0


def mark_deletion_handled(db: Session, customer_id: int, note: str | None, actor: CurrentUser, request: Request) -> None:
    if db.get(Customer, customer_id) is None:
        raise not_found("Customer")
    r = db.scalar(select(CustomerDeletionRequest).where(
        CustomerDeletionRequest.customer_id == customer_id, CustomerDeletionRequest.status == PENDING,
    ).with_for_update(of=CustomerDeletionRequest))
    if r is None:
        raise AppError(409, "no_pending_request", "This customer has no deletion request waiting")
    r.status = DeletionRequestStatus.HANDLED.value
    r.handled_at = _now()
    r.handled_by_id = actor.id
    r.handling_note = (note or "").strip() or None
    audit.record(db, actor_id=actor.id, action="customer.delete_request_handled", entity_type="customer",
                 entity_id=customer_id, details={"request_id": r.id}, request=request)
    db.commit()
