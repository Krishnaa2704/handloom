"""Product creation, updates, public search/filtering and facets."""
import math
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import Request
from sqlalchemy import Select, and_, func, literal, literal_column, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from ..core import audit
from ..core.enums import ImageKind, ImageStatus, ProductStatus as S, ReviewAction
from ..core.errors import AppError, conflict, not_found, unprocessable
from ..core.security import CurrentUser
from ..core.text import random_suffix, slugify
from ..models import (
    Category,
    Color,
    Material,
    Product,
    ProductImage,
    ProductReview,
    ProductVariant,
    Tag,
    product_secondary_colors,
)
from ..schemas.product import ProductWrite
from .workflow import ensure_can_edit

SIMPLE_FIELDS = [
    "name", "short_description", "description", "price", "compare_at_price", "currency",
    "availability", "stock_quantity", "category_id", "material_id", "primary_color_id",
    "pattern", "occasion", "region", "search_keywords", "weave_type", "border_type",
    "pallu_details", "zari_details", "length_m", "width_m", "has_blouse_piece",
    "blouse_description", "care_instructions", "handloom_verified", "artisan_info",
]
ADMIN_ONLY_FIELDS = {"is_featured", "handloom_verified", "artisan_info"}


def search_vector():
    """Must match the GIN index expression in the initial migration."""
    return func.to_tsvector(
        literal_column("'english'::regconfig"),
        func.coalesce(Product.name, "")
        + " "
        + func.coalesce(Product.search_keywords, "")
        + " "
        + func.coalesce(Product.weave_type, "")
        + " "
        + func.coalesce(Product.short_description, ""),
    )


# ---------------- lookups ----------------
def get_product(db: Session, product_id: int) -> Product:
    p = db.get(Product, product_id)
    if p is None:
        raise not_found("Product")
    return p


def _check_refs(db: Session, data: ProductWrite) -> None:
    errors = []
    for field, model in (("category_id", Category), ("material_id", Material), ("primary_color_id", Color)):
        val = getattr(data, field)
        if val is not None and db.get(model, val) is None:
            errors.append({"field": field, "message": "Selected option no longer exists"})
    if data.secondary_color_ids:
        found = db.scalars(select(Color.id).where(Color.id.in_(data.secondary_color_ids))).all()
        if len(set(found)) != len(set(data.secondary_color_ids)):
            errors.append({"field": "secondary_color_ids", "message": "One of the colours no longer exists"})
    if errors:
        raise unprocessable("Some selected options are invalid", details=errors)


def _unique_slug(db: Session, base: str, exclude_id: int | None = None) -> str:
    slug = base
    while True:
        q = select(Product.id).where(Product.slug == slug)
        if exclude_id:
            q = q.where(Product.id != exclude_id)
        if db.scalar(q) is None:
            return slug
        slug = f"{base}-{random_suffix(4)}"


def _generate_sku(db: Session, data: ProductWrite) -> str:
    prefix = "HL"
    if data.category_id:
        cat = db.get(Category, data.category_id)
        if cat:
            prefix += "-" + "".join(w[0] for w in cat.name.split()[:3]).upper()
    while True:
        sku = f"{prefix}-{random_suffix(6).upper()}"
        if db.scalar(select(Product.id).where(Product.sku == sku)) is None:
            return sku


def _sync_tags(db: Session, p: Product, names: list[str]) -> None:
    tags = []
    for name in names:
        slug = slugify(name, 100)
        tag = db.scalar(select(Tag).where(Tag.slug == slug))
        if tag is None:
            tag = Tag(name=name, slug=slug)
            db.add(tag)
            db.flush()
        tags.append(tag)
    p.tags = tags


def _sync_variants(db: Session, p: Product, data: ProductWrite) -> None:
    existing = {v.id: v for v in p.variants}
    image_ids = {i.id for i in p.images}
    keep = []
    for idx, vw in enumerate(data.variants):
        if vw.image_id is not None and vw.image_id not in image_ids:
            raise unprocessable("A variant points to an image from another product", details=[{"field": f"variants.{idx}.image_id", "message": "Invalid image"}])
        if vw.color_id is not None and db.get(Color, vw.color_id) is None:
            raise unprocessable("A variant colour no longer exists", details=[{"field": f"variants.{idx}.color_id", "message": "Invalid colour"}])
        if vw.id is not None:
            v = existing.get(vw.id)
            if v is None:
                raise unprocessable("Variant not found on this product", details=[{"field": f"variants.{idx}.id", "message": "Unknown variant"}])
        else:
            v = ProductVariant(sku="")
            p.variants.append(v)
        sku = vw.sku or v.sku or f"{p.sku}-V{idx + 1}-{random_suffix(3).upper()}"
        clash = db.scalar(select(ProductVariant.id).where(ProductVariant.sku == sku, ProductVariant.id != (v.id or 0)))
        if clash or sku == p.sku:
            raise conflict(f"Variant SKU {sku} is already used", "duplicate_sku")
        v.name, v.sku, v.color_id = vw.name, sku, vw.color_id
        v.price_override, v.availability, v.image_id, v.sort_order = (
            vw.price_override, vw.availability.value, vw.image_id, idx,
        )
        keep.append(v)
    p.variants = keep


def _apply(db: Session, p: Product, data: ProductWrite, actor: CurrentUser) -> None:
    for f in SIMPLE_FIELDS:
        if f in ADMIN_ONLY_FIELDS and not actor.is_admin:
            continue
        val = getattr(data, f)
        if hasattr(val, "value"):
            val = val.value
        setattr(p, f, val)
    if actor.is_admin:
        p.is_featured = data.is_featured
    if not p.handloom_verified:
        p.artisan_info = None
    p.secondary_colors = (
        list(db.scalars(select(Color).where(Color.id.in_(data.secondary_color_ids)))) if data.secondary_color_ids else []
    )
    _sync_tags(db, p, data.tags)
    p.updated_by_id = actor.id


def find_by_idempotency_key(db: Session, key: str | None) -> Product | None:
    return db.scalar(select(Product).where(Product.idempotency_key == key)) if key else None


def replay_create(db: Session, key: str | None, actor: CurrentUser) -> Product | None:
    """The draft an earlier request with this Idempotency-Key created, if any.

    Keys are only honoured for their creator; anyone else gets a conflict, never the product.
    """
    p = find_by_idempotency_key(db, key)
    if p is not None and p.created_by_id != actor.id:
        raise conflict("This request key was already used. Reload the page and try again.", "idempotency_key_reused")
    return p


def create_product(
    db: Session, data: ProductWrite, actor: CurrentUser, request: Request | None, allow_duplicate: bool = False,
    idempotency_key: str | None = None,
) -> Product:
    _check_refs(db, data)
    if data.sku and db.scalar(select(Product.id).where(func.lower(Product.sku) == data.sku.lower())):
        raise conflict(f"SKU {data.sku} already exists", "duplicate_sku")
    if data.slug and db.scalar(select(Product.id).where(Product.slug == data.slug)):
        raise conflict("That URL slug is already used", "duplicate_slug")
    if not allow_duplicate:
        dup = db.scalar(
            select(Product.id).where(
                func.lower(Product.name) == data.name.lower(),
                Product.category_id.is_not_distinct_from(data.category_id),
                Product.primary_color_id.is_not_distinct_from(data.primary_color_id),
                Product.price == data.price,
                Product.status != S.ARCHIVED.value,
            )
        )
        if dup:
            # The "duplicate" may be the draft a retried request already created.
            if (replayed := replay_create(db, idempotency_key, actor)) is not None:
                return replayed
            raise conflict(
                "A product with the same name, category, colour and price already exists",
                "possible_duplicate",
                {"product_id": dup},
            )
    p = Product(
        sku=(data.sku or _generate_sku(db, data)).upper(),
        slug=data.slug or _unique_slug(db, slugify(data.name)),
        name=data.name,
        price=data.price,
        status=S.DRAFT.value,
        created_by_id=actor.id,
        idempotency_key=idempotency_key,
    )
    try:
        db.add(p)
        _apply(db, p, data, actor)
        db.flush()
        _sync_variants(db, p, data)
        db.add(ProductReview(product_id=p.id, author_id=actor.id, action=ReviewAction.CREATED.value, to_status=p.status))
        audit.record(db, actor_id=actor.id, action="product.create", entity_type="product", entity_id=p.id,
                     details={"sku": p.sku, "name": p.name}, request=request)
        db.commit()
    except IntegrityError:
        # Two attempts of the same create raced; the other one won. Return its draft.
        db.rollback()
        if (winner := replay_create(db, idempotency_key, actor)) is None:
            raise
        return winner
    db.refresh(p)
    return p


def _same_instant(a: datetime, b: datetime) -> bool:
    if a.tzinfo is None:
        a = a.replace(tzinfo=timezone.utc)
    if b.tzinfo is None:
        b = b.replace(tzinfo=timezone.utc)
    return a == b


def lock_for_edit(db: Session, p: Product, actor: CurrentUser, expected_updated_at: datetime | None) -> None:
    """Lock the product row, re-read it and refuse stale or no-longer-allowed edits.

    The row lock serialises concurrent saves of the same product (two tabs, a phone
    retrying), so the check-then-write below cannot interleave with another save.
    """
    db.execute(select(Product.id).where(Product.id == p.id).with_for_update())
    db.refresh(p)
    ensure_can_edit(actor, p)
    if expected_updated_at is not None and not _same_instant(p.updated_at, expected_updated_at):
        raise conflict(
            "This saree was changed somewhere else (another tab, phone or a reviewer) after you opened it. "
            "Load the latest version before saving again.",
            "edit_conflict",
            {"updated_at": p.updated_at.isoformat(), "status": p.status},
        )


def update_product(db: Session, p: Product, data: ProductWrite, actor: CurrentUser, request: Request | None) -> Product:
    lock_for_edit(db, p, actor, data.expected_updated_at)
    _check_refs(db, data)
    changes = {}
    if data.sku and data.sku.upper() != p.sku:
        if db.scalar(select(Product.id).where(func.lower(Product.sku) == data.sku.lower(), Product.id != p.id)):
            raise conflict(f"SKU {data.sku} already exists", "duplicate_sku")
        changes["sku"] = [p.sku, data.sku.upper()]
        p.sku = data.sku.upper()
    if data.slug and data.slug != p.slug:
        if p.status == S.PUBLISHED and not actor.is_admin:
            raise AppError(403, "forbidden", "Only admins can change the URL of a published product")
        if db.scalar(select(Product.id).where(Product.slug == data.slug, Product.id != p.id)):
            raise conflict("That URL slug is already used", "duplicate_slug")
        changes["slug"] = [p.slug, data.slug]
        p.slug = data.slug
    for f in ("name", "price", "availability", "category_id"):
        old, new = getattr(p, f), getattr(data, f)
        new = getattr(new, "value", new)
        if old != new:
            changes[f] = [str(old), str(new)]
    _apply(db, p, data, actor)
    _sync_variants(db, p, data)
    # Every save moves the version on, even one that only changes tags or colours
    # (association rows don't touch the product row), so stale tabs always see 409.
    p.updated_at = func.now()
    audit.record(db, actor_id=actor.id, action="product.update", entity_type="product", entity_id=p.id,
                 details={"changes": changes, "status": p.status}, request=request)
    db.commit()
    db.refresh(p)
    return p


# ---------------- staff listing ----------------
def staff_query(
    *, status: str | None, q: str | None, category_id: int | None, created_by_id: int | None
) -> Select:
    stmt = select(Product)
    if status == "active":
        stmt = stmt.where(Product.status != S.ARCHIVED.value)
    elif status == "awaiting_review":
        stmt = stmt.where(Product.status.in_([S.SUBMITTED.value, S.UNDER_REVIEW.value]))
    elif status:
        stmt = stmt.where(Product.status == status)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Product.name.ilike(like), Product.sku.ilike(like)))
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    if created_by_id:
        stmt = stmt.where(Product.created_by_id == created_by_id)
    return stmt


def paginate(db: Session, stmt: Select, page: int, page_size: int, order_by) -> tuple[list, int]:
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).with_only_columns(Product.id).subquery()))
    rows = db.scalars(stmt.order_by(*order_by).limit(page_size).offset((page - 1) * page_size)).unique().all()
    return list(rows), int(total or 0)


def pages(total: int, page_size: int) -> int:
    return max(1, math.ceil(total / page_size))


# ---------------- public listing ----------------
# Arrival time, or the later of arrival and last new-photo time, for What's New.
_whats_new = func.greatest(Product.published_at, Product.media_published_at)

SORTS = {
    "newest": (Product.published_at.desc().nulls_last(), Product.id.desc()),
    "recently_updated": (Product.media_published_at.desc().nulls_last(), Product.id.desc()),
    "whats_new": (_whats_new.desc().nulls_last(), Product.id.desc()),
    "price_asc": (Product.price.asc(), Product.id.desc()),
    "price_desc": (Product.price.desc(), Product.id.desc()),
    "featured": (Product.is_featured.desc(), Product.published_at.desc().nulls_last(), Product.id.desc()),
    "name": (Product.name.asc(), Product.id.asc()),
}


def _csv(value: str | None) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()][:20]


def public_query(
    *,
    q: str | None = None,
    category: str | None = None,
    material: str | None = None,
    color: str | None = None,
    occasion: str | None = None,
    availability: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    featured: bool | None = None,
    photos_updated: bool | None = None,
) -> Select:
    stmt = select(Product).where(Product.status == S.PUBLISHED.value)
    if photos_updated:
        # Only listings that received new approved photos after they first went live.
        stmt = stmt.where(Product.media_published_at > Product.published_at)
    if q and q.strip():
        term = q.strip()[:100]
        cat = aliased(Category)
        mat = aliased(Material)
        like = f"%{term}%"
        stmt = (
            stmt.outerjoin(cat, cat.id == Product.category_id)
            .outerjoin(mat, mat.id == Product.material_id)
            .where(
                or_(
                    search_vector().op("@@")(func.websearch_to_tsquery("english", term)),
                    Product.name.ilike(like),
                    Product.search_keywords.ilike(like),
                    cat.name.ilike(like),
                    mat.name.ilike(like),
                )
            )
        )
    if slugs := _csv(category):
        stmt = stmt.where(Product.category_id.in_(select(Category.id).where(Category.slug.in_(slugs))))
    if slugs := _csv(material):
        stmt = stmt.where(Product.material_id.in_(select(Material.id).where(Material.slug.in_(slugs))))
    if slugs := _csv(color):
        color_ids = select(Color.id).where(Color.slug.in_(slugs))
        secondary = select(product_secondary_colors.c.product_id).where(
            product_secondary_colors.c.color_id.in_(color_ids)
        )
        stmt = stmt.where(or_(Product.primary_color_id.in_(color_ids), Product.id.in_(secondary)))
    if values := _csv(occasion):
        stmt = stmt.where(func.lower(Product.occasion).in_([v.lower() for v in values]))
    if values := _csv(availability):
        stmt = stmt.where(Product.availability.in_(values))
    if min_price is not None:
        stmt = stmt.where(Product.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Product.price <= max_price)
    if featured:
        stmt = stmt.where(Product.is_featured.is_(True))
    return stmt


def get_public_product(db: Session, slug_or_id: str) -> Product:
    cond = Product.slug == slug_or_id
    if slug_or_id.isdigit():
        cond = or_(cond, Product.id == int(slug_or_id))
    p = db.scalar(select(Product).where(cond, Product.status == S.PUBLISHED.value))
    if p is None:
        # Once public, now unpublished or archived: "gone" (410), without any product data.
        if db.scalar(select(Product.id).where(cond, Product.published_at.is_not(None))) is not None:
            raise AppError(410, "no_longer_available", "This saree is no longer available")
        raise not_found("Saree")
    return p


def related_products(db: Session, p: Product, limit: int = 8) -> list[Product]:
    same_cat = (Product.category_id == p.category_id) if p.category_id else literal(False)
    stmt = (
        select(Product)
        .where(
            Product.status == S.PUBLISHED.value,
            Product.id != p.id,
            or_(same_cat, Product.material_id == p.material_id, Product.primary_color_id == p.primary_color_id),
        )
        .order_by(same_cat.desc(), Product.published_at.desc().nulls_last())
        .limit(limit)
    )
    return list(db.scalars(stmt).unique())


def facets(db: Session) -> dict:
    published = Product.status == S.PUBLISHED.value

    def grouped(model, fk, extra=()):
        rows = db.execute(
            select(model.slug, model.name, *extra, func.count(Product.id))
            .join(Product, and_(fk == model.id, published))
            .where(model.is_active.is_(True))
            .group_by(model.id)
            .order_by(model.name)
        ).all()
        return rows

    cats = db.execute(
        select(Category.slug, Category.name, func.count(Product.id))
        .join(Product, and_(Product.category_id == Category.id, published))
        .where(Category.is_active.is_(True))
        .group_by(Category.id)
        .order_by(Category.sort_order, Category.name)
    ).all()
    mats = grouped(Material, Product.material_id)
    cols = grouped(Color, Product.primary_color_id, (Color.hex,))
    occ = db.execute(
        select(Product.occasion, func.count(Product.id))
        .where(published, Product.occasion.is_not(None))
        .group_by(Product.occasion)
        .order_by(Product.occasion)
    ).all()
    lo, hi = db.execute(select(func.min(Product.price), func.max(Product.price)).where(published)).one()
    return {
        "categories": [{"slug": s, "name": n, "count": c} for s, n, c in cats],
        "materials": [{"slug": s, "name": n, "count": c} for s, n, c in mats],
        "colors": [{"slug": s, "name": n, "hex": h, "count": c} for s, n, h, c in cols],
        "occasions": [{"slug": o, "name": o, "count": c} for o, c in occ],
        "price_min": float(lo or 0),
        "price_max": float(hi or 0),
    }


def category_covers(db: Session) -> dict[int, tuple[int, str]]:
    """category_id -> (published count, thumb key of the newest published product)."""
    out: dict[int, tuple[int, str]] = {}
    rows = db.execute(
        select(Product.category_id, ProductImage.thumb_key)
        .join(ProductImage, ProductImage.product_id == Product.id)
        .where(
            Product.status == S.PUBLISHED.value,
            ProductImage.kind == ImageKind.ORIGINAL.value,
            ProductImage.status == ImageStatus.APPROVED.value,
        )
        .order_by(Product.category_id, Product.is_featured.desc(), Product.published_at.desc(), ProductImage.sort_order)
    ).all()
    counts = dict(
        db.execute(
            select(Product.category_id, func.count(Product.id))
            .where(Product.status == S.PUBLISHED.value)
            .group_by(Product.category_id)
        ).all()
    )
    for cid, key in rows:
        if cid is not None and cid not in out:
            out[cid] = (counts.get(cid, 0), key)
    return out
