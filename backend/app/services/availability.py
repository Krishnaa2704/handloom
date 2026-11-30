"""Public availability derived from stock balances. Customers never see counts.

States:
- available: more than LIMITED_STOCK units on hand across all locations
- limited:   1..LIMITED_STOCK units on hand
- confirm:   no stock records yet, made to order, or units only in transit
- sold_out:  counted and none on hand (or the admin marked it out of stock)

The manual `availability` field stays as an override: made_to_order always shows
"confirm", out_of_stock always shows "sold_out". It can never create availability.

The same rules exist twice: in Python (for serialising loaded products) and as a SQL
expression (for hiding/demoting sold-out products in listings). Tests check both agree.
"""
from sqlalchemy import Select, and_, case, exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from ..core.config import get_settings
from ..core.enums import Availability, AvailabilityState as A, SoldOutPolicy
from ..models import InventoryBalance, Product, ProductVariant

LIMITED_STOCK = 2


def item_state(manual: str, has_records: bool, on_hand: int, in_transit: int) -> A:
    if manual == Availability.MADE_TO_ORDER:
        return A.CONFIRM
    if manual == Availability.OUT_OF_STOCK:
        return A.SOLD_OUT
    if not has_records:
        return A.CONFIRM
    if on_hand > LIMITED_STOCK:
        return A.AVAILABLE
    if on_hand >= 1:
        return A.LIMITED
    if in_transit > 0:
        return A.CONFIRM
    return A.SOLD_OUT


def _totals(p: Product) -> dict[int | None, tuple[int, int]]:
    out: dict[int | None, tuple[int, int]] = {}
    for b in p.inventory_balances:
        on, tr = out.get(b.variant_id, (0, 0))
        out[b.variant_id] = (on + b.on_hand, tr + b.in_transit)
    return out


def variant_states(p: Product) -> dict[int, A]:
    totals = _totals(p)
    states = {}
    for v in p.variants:
        manual = p.availability if p.availability != Availability.IN_STOCK else v.availability
        on, tr = totals.get(v.id, (0, 0))
        states[v.id] = item_state(manual, v.id in totals, on, tr)
    return states


def product_state(p: Product) -> A:
    if p.availability in (Availability.MADE_TO_ORDER, Availability.OUT_OF_STOCK):
        return item_state(p.availability, False, 0, 0)
    totals = _totals(p)
    items: list[tuple[str, bool, int, int]] = []
    if not p.variants or None in totals:  # product-level item (or legacy product-level stock)
        on, tr = totals.get(None, (0, 0))
        items.append((Availability.IN_STOCK.value, None in totals, on, tr))
    for v in p.variants:
        on, tr = totals.get(v.id, (0, 0))
        items.append((v.availability, v.id in totals, on, tr))
    stocked, any_confirm = 0, False
    for manual, has, on, tr in items:
        s = item_state(manual, has, on, tr)
        if s in (A.AVAILABLE, A.LIMITED):
            stocked += on
        elif s == A.CONFIRM:
            any_confirm = True
    if stocked > LIMITED_STOCK:
        return A.AVAILABLE
    if stocked >= 1:
        return A.LIMITED
    return A.CONFIRM if any_confirm else A.SOLD_OUT


def state_expr():
    """SQL CASE equivalent of product_state(), correlated to Product."""
    B, B2, V = InventoryBalance, aliased(InventoryBalance), ProductVariant
    in_stock = Availability.IN_STOCK.value
    stocked_total = (
        select(func.coalesce(func.sum(B.on_hand), 0))
        .select_from(B)
        .outerjoin(V, V.id == B.variant_id)
        .where(B.product_id == Product.id, or_(B.variant_id.is_(None), V.availability == in_stock))
        .correlate(Product)
        .scalar_subquery()
    )
    has_variants = exists().where(V.product_id == Product.id).correlate(Product)
    product_records = exists().where(B.product_id == Product.id, B.variant_id.is_(None)).correlate(Product)
    product_transit = exists().where(
        B.product_id == Product.id, B.variant_id.is_(None), B.in_transit > 0
    ).correlate(Product)
    variant_confirm = (
        exists()
        .where(
            V.product_id == Product.id,
            or_(
                V.availability == Availability.MADE_TO_ORDER.value,
                and_(
                    V.availability == in_stock,
                    or_(
                        ~exists().where(B2.variant_id == V.id).correlate(V),
                        exists().where(B2.variant_id == V.id, B2.in_transit > 0).correlate(V),
                    ),
                ),
            ),
        )
        .correlate(Product)
    )
    confirm = or_(
        and_(~has_variants, or_(~product_records, product_transit)),
        and_(has_variants, product_transit),
        variant_confirm,
    )
    return case(
        (Product.availability == Availability.MADE_TO_ORDER.value, A.CONFIRM.value),
        (Product.availability == Availability.OUT_OF_STOCK.value, A.SOLD_OUT.value),
        (stocked_total > LIMITED_STOCK, A.AVAILABLE.value),
        (stocked_total >= 1, A.LIMITED.value),
        (confirm, A.CONFIRM.value),
        else_=A.SOLD_OUT.value,
    )


def sql_states(db: Session, product_ids: list[int]) -> dict[int, str]:
    rows = db.execute(select(Product.id, state_expr()).where(Product.id.in_(product_ids))).all()
    return dict(rows)


# ---------------- sold-out display policy ----------------
def get_sold_out_policy(db: Session) -> SoldOutPolicy:
    """How sold-out sarees appear in public listings.

    The admin-editable value in site settings wins; the SOLD_OUT_POLICY environment
    value is only the fallback before the settings row has been created."""
    from ..models import SiteSettings  # local import: settings module depends on catalogue models
    from .site_settings import SITE_SETTINGS_ID

    stored = db.scalar(select(SiteSettings.sold_out_policy).where(SiteSettings.id == SITE_SETTINGS_ID))
    raw = (stored or get_settings().sold_out_policy or "").strip().lower()
    try:
        return SoldOutPolicy(raw)
    except ValueError:
        return SoldOutPolicy.SHOW


def apply_sold_out_policy(db: Session, stmt: Select, order: tuple) -> tuple[Select, tuple]:
    policy = get_sold_out_policy(db)
    if policy == SoldOutPolicy.HIDE:
        return stmt.where(state_expr() != A.SOLD_OUT.value), order
    if policy == SoldOutPolicy.DEMOTE:
        return stmt, ((state_expr() == A.SOLD_OUT.value).asc(), *order)
    return stmt, order


def apply_policy_to_list(db: Session, products: list[Product]) -> list[Product]:
    """Same policy for lists built in Python (e.g. related products)."""
    policy = get_sold_out_policy(db)
    if policy == SoldOutPolicy.HIDE:
        return [p for p in products if product_state(p) != A.SOLD_OUT]
    if policy == SoldOutPolicy.DEMOTE:
        return sorted(products, key=lambda p: product_state(p) == A.SOLD_OUT)
    return products
