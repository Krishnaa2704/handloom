"""Worker portal helpers: status tabs, reviewer feedback, recent choices, "start from my last saree".

Every query here is scoped to the signed-in worker's own products.
"""
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from ..core.enums import ProductStatus as S, ReviewAction
from ..models import Product, ProductReview

TABS: dict[str, list[str]] = {
    "drafts": [S.DRAFT.value],
    "in_review": [S.SUBMITTED.value, S.UNDER_REVIEW.value],
    "changes": [S.CHANGES_REQUESTED.value],
    "rejected": [S.REJECTED.value],
    "approved": [S.APPROVED.value, S.PUBLISHED.value],
    "archived": [S.ARCHIVED.value],
}

# Fields copied by "start from my last saree". Never photos, SKU, slug, name,
# description, colours, variants, stock or admin-only fields.
TEMPLATE_FIELDS = [
    "category_id", "material_id", "weave_type", "border_type", "zari_details", "care_instructions",
    "price", "compare_at_price", "length_m", "width_m", "has_blouse_piece", "blouse_description", "occasion",
]


def last_activity():
    latest_review = (
        select(func.max(ProductReview.created_at)).where(ProductReview.product_id == Product.id)
        .correlate(Product).scalar_subquery()
    )
    return func.greatest(Product.updated_at, func.coalesce(latest_review, Product.updated_at))


def apply_tab(stmt: Select, tab: str | None) -> Select:
    if tab in TABS:
        return stmt.where(Product.status.in_(TABS[tab]))
    if tab == "all":
        return stmt.where(Product.status != S.ARCHIVED.value)
    return stmt


def tab_counts(db: Session, worker_id: int) -> dict[str, int]:
    by_status = dict(
        db.execute(
            select(Product.status, func.count(Product.id)).where(Product.created_by_id == worker_id).group_by(Product.status)
        ).all()
    )
    counts = {tab: sum(by_status.get(s, 0) for s in statuses) for tab, statuses in TABS.items()}
    counts["all"] = sum(n for s, n in by_status.items() if s != S.ARCHIVED.value)
    return counts


def feedback_for(db: Session, products: list[Product]) -> dict[int, ProductReview]:
    """Latest reviewer decision note for items that need the worker's action."""
    ids = [p.id for p in products if p.status in (S.CHANGES_REQUESTED.value, S.REJECTED.value)]
    if not ids:
        return {}
    rows = db.scalars(
        select(ProductReview)
        .where(
            ProductReview.product_id.in_(ids),
            ProductReview.action.in_([ReviewAction.CHANGES_REQUESTED.value, ReviewAction.REJECTED.value]),
            ProductReview.comment.is_not(None),
        )
        .order_by(ProductReview.created_at.desc(), ProductReview.id.desc())
    ).all()
    out: dict[int, ProductReview] = {}
    for r in rows:
        out.setdefault(r.product_id, r)
    return out


def _distinct(values, limit: int = 5) -> list:
    seen, out = set(), []
    for v in values:
        if v is None or (isinstance(v, str) and not v.strip()):
            continue
        key = v.strip().lower() if isinstance(v, str) else v
        if key not in seen:
            seen.add(key)
            out.append(v.strip() if isinstance(v, str) else v)
        if len(out) >= limit:
            break
    return out


def recent_choices(db: Session, worker_id: int) -> dict[str, list]:
    rows = db.execute(
        select(
            Product.category_id, Product.material_id, Product.primary_color_id,
            Product.weave_type, Product.border_type, Product.occasion,
        )
        .where(Product.created_by_id == worker_id)
        .order_by(Product.created_at.desc(), Product.id.desc())
        .limit(30)
    ).all()
    return {
        "category_ids": _distinct(r[0] for r in rows),
        "material_ids": _distinct(r[1] for r in rows),
        "color_ids": _distinct((r[2] for r in rows), 6),
        "weave_types": _distinct(r[3] for r in rows),
        "border_types": _distinct(r[4] for r in rows),
        "occasions": _distinct(r[5] for r in rows),
    }


def last_saree(db: Session, worker_id: int, exclude_id: int | None) -> dict | None:
    stmt = (
        select(Product)
        .where(Product.created_by_id == worker_id, Product.status != S.ARCHIVED.value, Product.category_id.is_not(None))
        .order_by(Product.created_at.desc(), Product.id.desc())
        .limit(1)
    )
    if exclude_id:
        stmt = stmt.where(Product.id != exclude_id)
    p = db.scalars(stmt).unique().first()
    if p is None:
        return None
    fields = {}
    for f in TEMPLATE_FIELDS:
        v = getattr(p, f)
        fields[f] = str(v) if f in ("price", "compare_at_price", "length_m", "width_m") and v is not None else v
    return {
        "source": {"id": p.id, "name": p.name, "sku": p.sku, "category": p.category.name if p.category else None},
        "fields": fields,
    }
