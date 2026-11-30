"""Inventory operations. Every write is one transaction:

1. make sure a balance row exists for each (location, item) touched
   (INSERT ... ON CONFLICT DO NOTHING, in a fixed key order),
2. lock those rows with SELECT ... FOR UPDATE in id order (no deadlocks between
   concurrent operations),
3. check nothing goes negative, update balances and append ledger movements
   with the resulting balance,
4. write the audit entry and commit, or roll everything back.

Idempotency: a client key K is stored on the movements as "K:1", "K:2", ... A retry
with the same key returns the movements recorded the first time instead of applying
them again (also when two retries race: the unique index decides the winner).
"""
from dataclasses import dataclass, field

from fastapi import Request
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core import audit
from ..core.enums import ImageKind, ImageStatus, MovementKind as K, ProductStatus
from ..core.errors import AppError, conflict, forbidden, not_found, unprocessable
from ..core.security import CurrentUser
from ..core.storage import signed_media_path
from ..models import (
    InventoryBalance as B,
    Location,
    Product,
    ProductImage,
    ProductVariant,
    StockMovement,
    StockTransfer,
    User,
    WorkerLocation,
)
from ..schemas.common import UserRef
from ..schemas.inventory import (
    BalanceItem,
    BalanceLocation,
    LocationOut,
    LocationRef,
    MovementOut,
    StockItemRef,
)

IDEMPOTENCY_CONSTRAINT = "uq_stock_movements_idempotency_key"
WORKER_KINDS = {K.RECEIPT.value, K.SALE_RETAIL.value, K.DAMAGE.value}
LOW_STOCK = 2


# ---------------- items ----------------
@dataclass(frozen=True)
class Item:
    product_id: int
    variant_id: int | None
    sku: str
    product_name: str
    variant_name: str | None
    product_status: str

    @property
    def key(self) -> tuple[int, int]:
        return (self.product_id, self.variant_id or 0)

    def ref(self, thumb_url: str | None = None) -> StockItemRef:
        return StockItemRef(
            product_id=self.product_id, variant_id=self.variant_id, sku=self.sku, product_name=self.product_name,
            variant_name=self.variant_name, product_status=self.product_status, thumb_url=thumb_url,
        )


def resolve_skus(db: Session, skus: list[str]) -> dict[str, Item | str]:
    """Map each SKU (case-insensitive) to its stock item, or to an error message."""
    wanted = {s.strip().upper() for s in skus if s and s.strip()}
    if not wanted:
        return {}
    found: dict[str, list[Item]] = {}
    variant_rows = db.execute(
        select(ProductVariant.id, ProductVariant.product_id, ProductVariant.sku, ProductVariant.name,
               Product.name, Product.status)
        .join(Product, Product.id == ProductVariant.product_id)
        .where(func.upper(ProductVariant.sku).in_(wanted))
    ).all()
    for vid, pid, sku, vname, pname, status in variant_rows:
        found.setdefault(sku.upper(), []).append(Item(pid, vid, sku, pname, vname, status))
    has_variants = exists().where(ProductVariant.product_id == Product.id)
    legacy = exists().where(B.product_id == Product.id, B.variant_id.is_(None))
    product_rows = db.execute(
        select(Product.id, Product.sku, Product.name, Product.status, has_variants, legacy)
        .where(func.upper(Product.sku).in_(wanted))
    ).all()
    variant_skus: dict[int, list[str]] = {}
    for pid, sku, name, status, with_variants, has_legacy in product_rows:
        if with_variants and not has_legacy:
            variant_skus[pid] = []
            found.setdefault(sku.upper(), []).append(f"variants:{pid}")  # type: ignore[arg-type]
        else:
            found.setdefault(sku.upper(), []).append(Item(pid, None, sku, name, None, status))
    if variant_skus:
        for pid, vsku in db.execute(
            select(ProductVariant.product_id, ProductVariant.sku)
            .where(ProductVariant.product_id.in_(variant_skus)).order_by(ProductVariant.sort_order, ProductVariant.id)
        ):
            variant_skus[pid].append(vsku)
    out: dict[str, Item | str] = {}
    for sku in wanted:
        matches = found.get(sku, [])
        if not matches:
            out[sku] = "Unknown SKU"
        elif len(matches) > 1:
            out[sku] = "This SKU matches more than one item"
        elif isinstance(matches[0], str):
            pid = int(matches[0].split(":")[1])
            out[sku] = f"This saree has variants; use a variant SKU ({', '.join(variant_skus[pid])})"
        else:
            out[sku] = matches[0]
    return out


def resolve_sku(db: Session, sku: str) -> Item:
    result = resolve_skus(db, [sku]).get(sku.strip().upper(), "Unknown SKU")
    if isinstance(result, str):
        raise unprocessable(f"{sku}: {result}", "unknown_sku", [{"field": "sku", "message": result}])
    return result


def item_refs(db: Session, keys: set[tuple[int, int | None]], thumbs: bool = False) -> dict[tuple[int, int], StockItemRef]:
    """Display data for (product_id, variant_id) pairs, loaded with two small queries."""
    if not keys:
        return {}
    pids = {p for p, _ in keys}
    vids = {v for _, v in keys if v}
    products = {r[0]: r for r in db.execute(select(Product.id, Product.sku, Product.name, Product.status).where(Product.id.in_(pids)))}
    variants = {r[0]: r for r in db.execute(select(ProductVariant.id, ProductVariant.sku, ProductVariant.name).where(ProductVariant.id.in_(vids)))} if vids else {}
    thumb_by_product: dict[int, str] = {}
    if thumbs:
        for pid, key in db.execute(
            select(ProductImage.product_id, ProductImage.thumb_key)
            .where(ProductImage.product_id.in_(pids), ProductImage.kind == ImageKind.ORIGINAL.value,
                   ProductImage.status != ImageStatus.REJECTED.value)
            .order_by(ProductImage.product_id, ProductImage.sort_order, ProductImage.id)
        ):
            thumb_by_product.setdefault(pid, signed_media_path(key))
    out = {}
    for pid, vid in keys:
        _, psku, pname, status = products[pid]
        v = variants.get(vid) if vid else None
        out[(pid, vid or 0)] = StockItemRef(
            product_id=pid, variant_id=vid or None, sku=v[1] if v else psku, product_name=pname,
            variant_name=v[2] if v else None, product_status=status, thumb_url=thumb_by_product.get(pid),
        )
    return out


def has_stock_history(db: Session, product_id: int) -> bool:
    return bool(db.scalar(select(exists().where(B.product_id == product_id))))


# ---------------- locations ----------------
def location_ref(loc: Location) -> LocationRef:
    return LocationRef(id=loc.id, code=loc.code, name=loc.name)


def get_location(db: Session, location_id: int, *, active: bool = True) -> Location:
    loc = db.get(Location, location_id)
    if loc is None:
        raise not_found("Location")
    if active and not loc.is_active:
        raise conflict(f"{loc.name} is inactive", "location_inactive")
    return loc


def worker_location_ids(db: Session, user_id: int) -> set[int]:
    return set(db.scalars(
        select(WorkerLocation.location_id).join(Location, Location.id == WorkerLocation.location_id)
        .where(WorkerLocation.user_id == user_id, Location.is_active.is_(True))
    ))


def ensure_can_operate(db: Session, actor: CurrentUser, loc: Location, kind: str, *, as_worker: bool) -> None:
    """Admins may do anything; workers only receipts, retail sales and damage at their locations."""
    if not as_worker:
        return
    if kind not in WORKER_KINDS:
        raise forbidden("Workers can record receipts, retail sales and damage only")
    if loc.id not in worker_location_ids(db, actor.id):
        raise forbidden("You are not assigned to this location", "location_not_assigned")


def locations_out(db: Session) -> list[LocationOut]:
    locs = db.scalars(select(Location).order_by(Location.is_active.desc(), Location.name)).all()
    totals = dict(
        (lid, (on or 0, tr or 0)) for lid, on, tr in db.execute(
            select(B.location_id, func.sum(B.on_hand), func.sum(B.in_transit)).group_by(B.location_id)
        )
    )
    workers: dict[int, list[UserRef]] = {}
    for wl in db.scalars(select(WorkerLocation).order_by(WorkerLocation.created_at)):
        workers.setdefault(wl.location_id, []).append(UserRef(id=wl.user.id, full_name=wl.user.full_name, email=wl.user.email))
    return [
        LocationOut(id=l.id, code=l.code, name=l.name, kind=l.kind, is_active=l.is_active,
                    workers=workers.get(l.id, []), units_on_hand=int(totals.get(l.id, (0, 0))[0]),
                    units_in_transit=int(totals.get(l.id, (0, 0))[1]))
        for l in locs
    ]


def create_location(db: Session, data, actor: CurrentUser, request: Request | None) -> Location:
    if db.scalar(select(Location.id).where(Location.code == data.code)):
        raise conflict(f"Location code {data.code} is already used", "duplicate_code")
    loc = Location(code=data.code, name=data.name.strip(), kind=data.kind, is_active=True)
    db.add(loc)
    db.flush()
    audit.record(db, actor_id=actor.id, action="inventory.location.create", entity_type="location", entity_id=loc.id,
                 details={"code": loc.code, "name": loc.name, "kind": loc.kind}, request=request)
    db.commit()
    return loc


def update_location(db: Session, location_id: int, data, actor: CurrentUser, request: Request | None) -> Location:
    loc = db.scalar(select(Location).where(Location.id == location_id).with_for_update())
    if loc is None:
        raise not_found("Location")
    changes = {}
    if data.is_active is False and loc.is_active:
        on, tr = db.execute(
            select(func.coalesce(func.sum(B.on_hand), 0), func.coalesce(func.sum(B.in_transit), 0))
            .where(B.location_id == loc.id)
        ).one()
        open_transfers = db.scalar(select(func.count(StockTransfer.id)).where(
            or_(StockTransfer.from_location_id == loc.id, StockTransfer.to_location_id == loc.id),
            StockTransfer.status.in_(["draft", "dispatched"])))
        if on or tr or open_transfers:
            raise conflict("Move or write off the stock here and finish open transfers before deactivating",
                           "location_has_stock", {"on_hand": int(on), "in_transit": int(tr), "open_transfers": open_transfers})
    for f in ("name", "kind", "is_active"):
        v = getattr(data, f)
        if v is not None and v != getattr(loc, f):
            changes[f] = [getattr(loc, f), v]
            setattr(loc, f, v.strip() if isinstance(v, str) else v)
    audit.record(db, actor_id=actor.id, action="inventory.location.update", entity_type="location", entity_id=loc.id,
                 details={"changes": changes}, request=request)
    db.commit()
    return loc


def assign_workers(db: Session, location_id: int, user_ids: list[int], actor: CurrentUser, request: Request | None) -> None:
    loc = get_location(db, location_id, active=False)
    ids = set(user_ids)
    users = db.scalars(select(User).where(User.id.in_(ids))).all() if ids else []
    bad = [u.id for u in users if not u.has_role("worker")] + sorted(ids - {u.id for u in users})
    if bad:
        raise unprocessable("Only staff with the worker role can be assigned", details=[{"field": "user_ids", "message": f"Not a worker: {bad}"}])
    current = {wl.user_id: wl for wl in db.scalars(select(WorkerLocation).where(WorkerLocation.location_id == loc.id))}
    for uid in set(current) - ids:
        db.delete(current[uid])
    for uid in ids - set(current):
        db.add(WorkerLocation(user_id=uid, location_id=loc.id, assigned_by_id=actor.id))
    audit.record(db, actor_id=actor.id, action="inventory.location.workers", entity_type="location", entity_id=loc.id,
                 details={"added": sorted(ids - set(current)), "removed": sorted(set(current) - ids)}, request=request)
    db.commit()


def my_locations(db: Session, user_id: int) -> list[tuple[Location, bool]]:
    rows = db.scalars(
        select(WorkerLocation).join(Location, Location.id == WorkerLocation.location_id)
        .where(WorkerLocation.user_id == user_id, Location.is_active.is_(True)).order_by(Location.name)
    ).all()
    return [(wl.location, wl.is_current) for wl in rows]


def set_current_location(db: Session, actor: CurrentUser, location_id: int, request: Request | None) -> None:
    rows = {wl.location_id: wl for wl in db.scalars(select(WorkerLocation).where(WorkerLocation.user_id == actor.id).with_for_update(of=WorkerLocation))}
    target = rows.get(location_id)
    if target is None or not target.location.is_active:
        raise forbidden("You are not assigned to this location", "location_not_assigned")
    for wl in rows.values():
        if wl.is_current and wl is not target:
            wl.is_current = False
    db.flush()  # clear the old current row before setting the new one (partial unique index)
    target.is_current = True
    audit.record(db, actor_id=actor.id, action="inventory.worker.current_location", entity_type="location",
                 entity_id=location_id, request=request)
    db.commit()


# ---------------- the transactional core ----------------
@dataclass
class Line:
    location_id: int
    item: Item
    kind: str | None  # None: balance change without a ledger line (in-transit at the destination)
    delta: int = 0  # change to on_hand
    set_to: int | None = None  # counts: absolute on_hand; delta is worked out under the lock
    expected_on_hand: int | None = None
    transit_delta: int = 0
    reason: str | None = None
    reference: str | None = None
    transfer_id: int | None = None
    key: str | None = None
    row: int | None = None  # row/line number for error messages

    def matches(self, m: StockMovement) -> bool:
        same = (m.location_id, m.product_id, m.variant_id, m.kind) == (
            self.location_id, self.item.product_id, self.item.variant_id, self.kind)
        if self.set_to is not None:
            return same and m.balance_after == self.set_to
        return same and m.quantity == self.delta


class ReplayRace(Exception):
    """Another request with the same idempotency key committed first."""


def _ensure_and_lock(db: Session, lines: list[Line]) -> dict[tuple[int, int, int], B]:
    keys = sorted({(ln.location_id, ln.item.product_id, ln.item.variant_id or 0) for ln in lines})
    db.execute(
        pg_insert(B)
        .values([{"location_id": l, "product_id": p, "variant_id": v or None, "on_hand": 0, "in_transit": 0} for l, p, v in keys])
        .on_conflict_do_nothing()
    )
    conds = [
        and_(B.location_id == l, B.product_id == p, B.variant_id.is_(None) if not v else B.variant_id == v)
        for l, p, v in keys
    ]
    rows = db.scalars(
        select(B).where(or_(*conds)).order_by(B.id).with_for_update(of=B).execution_options(populate_existing=True)
    ).all()
    return {(b.location_id, b.product_id, b.variant_id or 0): b for b in rows}


def apply_lines(db: Session, lines: list[Line], actor_id: int | None) -> list[StockMovement]:
    """Apply all lines or none. Caller commits. Raises AppError (after rollback) on any problem."""
    balances = _ensure_and_lock(db, lines)
    locs = {l.id: l for l in db.scalars(select(Location).where(Location.id.in_({ln.location_id for ln in lines})))}
    errors, movements = [], []
    for ln in lines:
        b = balances[(ln.location_id, ln.item.product_id, ln.item.variant_id or 0)]
        where = {"sku": ln.item.sku, "location": locs[ln.location_id].code, **({"row": ln.row} if ln.row else {})}
        if ln.set_to is not None:
            if ln.expected_on_hand is not None and ln.expected_on_hand != b.on_hand:
                errors.append({**where, "code": "stock_changed", "on_hand": b.on_hand, "expected": ln.expected_on_hand,
                               "message": f"{ln.item.sku} at {where['location']}: stock changed since the preview"})
                continue
            ln.delta = ln.set_to - b.on_hand
        new_on_hand, new_transit = b.on_hand + ln.delta, b.in_transit + ln.transit_delta
        if new_on_hand < 0:
            errors.append({**where, "code": "insufficient_stock", "on_hand": b.on_hand, "requested": -ln.delta,
                           "message": f"{ln.item.sku} at {where['location']}: only {b.on_hand} on hand, {-ln.delta} needed"})
            continue
        if new_transit < 0:
            errors.append({**where, "code": "transit_mismatch", "message": f"{ln.item.sku}: in-transit quantity mismatch"})
            continue
        b.on_hand, b.in_transit = new_on_hand, new_transit
        if ln.kind:
            movements.append(StockMovement(
                kind=ln.kind, location_id=ln.location_id, product_id=ln.item.product_id, variant_id=ln.item.variant_id,
                quantity=ln.delta, balance_after=new_on_hand, actor_id=actor_id, reason=ln.reason,
                reference=ln.reference, transfer_id=ln.transfer_id, idempotency_key=ln.key,
            ))
    if errors:
        db.rollback()
        changed = all(e["code"] == "stock_changed" for e in errors)
        raise AppError(409, "stock_changed" if changed else "insufficient_stock",
                       "Stock changed since you checked it. Preview again." if changed
                       else "Not enough stock. Nothing was saved.", errors)
    db.add_all(movements)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if IDEMPOTENCY_CONSTRAINT in str(exc.orig):
            raise ReplayRace() from exc
        raise
    return movements


def _key(key: str | None, n: int) -> str | None:
    return f"{key}:{n}" if key else None


def find_replay(db: Session, key: str | None, lines: list[Line], actor_id: int) -> list[StockMovement] | None:
    if not key:
        return None
    keys = [_key(key, i + 1) for i in range(len(lines))]
    # One extra key detects a retry that has fewer lines than the original request.
    found = db.scalars(
        select(StockMovement).where(StockMovement.idempotency_key.in_([*keys, _key(key, len(lines) + 1)]))
        .order_by(StockMovement.id)
    ).all()
    if not found:
        return None
    by_key = {m.idempotency_key: m for m in found}
    ok = (
        len(found) == len(lines)
        and all(k in by_key for k in keys)
        and all(m.actor_id == actor_id for m in found)
        and all(ln.matches(by_key[k]) for ln, k in zip(lines, keys))
    )
    if not ok:
        raise conflict("This request key was already used for a different stock entry", "idempotency_conflict")
    return [by_key[k] for k in keys]


def run_idempotent(db: Session, key: str | None, lines: list[Line], actor: CurrentUser, audit_fn) -> tuple[list[StockMovement], bool]:
    """Apply `lines` once per key. Returns (movements, replayed)."""
    for i, ln in enumerate(lines):
        ln.key = _key(key, i + 1)
    replay = find_replay(db, key, lines, actor.id)
    if replay is not None:
        return replay, True
    try:
        movements = apply_lines(db, lines, actor.id)
    except ReplayRace:
        replay = find_replay(db, key, lines, actor.id)
        if replay is None:
            raise conflict("A duplicate request is still being processed. Try again.", "idempotency_conflict")
        return replay, True
    audit_fn(movements)
    db.commit()
    return movements, False


# ---------------- operations ----------------
def record_movement(db: Session, data, actor: CurrentUser, request: Request | None, *, as_worker: bool):
    loc = get_location(db, data.location_id)
    ensure_can_operate(db, actor, loc, data.kind, as_worker=as_worker)
    item = resolve_sku(db, data.sku)
    sign = -1 if data.kind in (K.SALE_RETAIL, K.SALE_BULK, K.DAMAGE) else 1
    qty = data.quantity if data.kind == K.ADJUSTMENT else sign * data.quantity
    line = Line(loc.id, item, data.kind, delta=qty, reason=data.reason, reference=data.reference)

    def _audit(ms):
        audit.record(db, actor_id=actor.id, action=f"inventory.movement.{data.kind}", entity_type="stock_movement",
                     entity_id=ms[0].id, details={"sku": item.sku, "location": loc.code, "quantity": qty,
                                                  "balance_after": ms[0].balance_after, "as_worker": as_worker},
                     request=request)

    return run_idempotent(db, data.idempotency_key, [line], actor, _audit)


def _resolve_lines(db: Session, skus: list[str]) -> dict[str, Item]:
    resolved = resolve_skus(db, skus)
    errors, seen = [], set()
    for i, sku in enumerate(skus):
        r = resolved.get(sku.strip().upper(), "Unknown SKU")
        if isinstance(r, str):
            errors.append({"field": f"lines.{i}.sku", "message": f"{sku}: {r}"})
        elif r.key in seen:
            errors.append({"field": f"lines.{i}.sku", "message": f"{sku} is listed twice"})
        else:
            seen.add(r.key)
    if errors:
        raise unprocessable("Some lines are invalid. Nothing was saved.", "invalid_lines", errors)
    return {s.strip().upper(): resolved[s.strip().upper()] for s in skus}  # type: ignore[misc]


def bulk_sale(db: Session, data, actor: CurrentUser, request: Request | None):
    loc = get_location(db, data.location_id)
    items = _resolve_lines(db, [ln.sku for ln in data.lines])
    lines = [Line(loc.id, items[ln.sku.upper()], K.SALE_BULK.value, delta=-ln.quantity, reason=data.note,
                  reference=data.reference, row=i + 1) for i, ln in enumerate(data.lines)]

    def _audit(ms):
        audit.record(db, actor_id=actor.id, action="inventory.bulk_sale", entity_type="stock_movement", entity_id=ms[0].id,
                     details={"location": loc.code, "reference": data.reference, "lines": len(ms),
                              "units": -sum(m.quantity for m in ms)}, request=request)

    return run_idempotent(db, data.idempotency_key, lines, actor, _audit)


def current_balances(db: Session, location_ids: set[int], items: list[Item]) -> dict[tuple[int, int, int], B]:
    if not items or not location_ids:
        return {}
    rows = db.scalars(select(B).where(B.location_id.in_(location_ids), B.product_id.in_({i.product_id for i in items}))).all()
    return {(b.location_id, b.product_id, b.variant_id or 0): b for b in rows}


def count_preview(db: Session, data) -> tuple[Location, list[dict]]:
    loc = get_location(db, data.location_id)
    resolved = resolve_skus(db, [ln.sku for ln in data.lines])
    items = [r for r in resolved.values() if not isinstance(r, str)]
    bal = current_balances(db, {loc.id}, items)
    out, seen = [], set()
    for i, ln in enumerate(data.lines):
        r = resolved.get(ln.sku.upper(), "Unknown SKU")
        error = r if isinstance(r, str) else ("Listed twice" if r.key in seen else None)
        b = None if isinstance(r, str) else bal.get((loc.id, *r.key))
        if not isinstance(r, str):
            seen.add(r.key)
        current = b.on_hand if b else 0
        out.append({"row": i + 1, "sku": ln.sku, "item": None if isinstance(r, str) else r.ref(), "has_record": b is not None,
                    "current_on_hand": current, "counted": ln.counted, "difference": ln.counted - current, "error": error})
    return loc, out


def count_confirm(db: Session, data, actor: CurrentUser, request: Request | None):
    if not data.idempotency_key:
        raise unprocessable("idempotency_key is required to confirm a count")
    loc = get_location(db, data.location_id)
    items = _resolve_lines(db, [ln.sku for ln in data.lines])
    lines = [Line(loc.id, items[ln.sku.upper()], K.OPENING_COUNT.value, set_to=ln.counted,
                  expected_on_hand=ln.expected_on_hand, reason=data.note, row=i + 1)
             for i, ln in enumerate(data.lines)]

    def _audit(ms):
        audit.record(db, actor_id=actor.id, action="inventory.count.confirm", entity_type="location", entity_id=loc.id,
                     details={"location": loc.code, "lines": len(ms), "net_change": sum(m.quantity for m in ms)},
                     request=request)

    return run_idempotent(db, data.idempotency_key, lines, actor, _audit)


# ---------------- reads ----------------
def movement_outs(db: Session, movements: list[StockMovement]) -> list[MovementOut]:
    refs = item_refs(db, {(m.product_id, m.variant_id) for m in movements})
    return [
        MovementOut(
            id=m.id, kind=m.kind, quantity=m.quantity, balance_after=m.balance_after, location=location_ref(m.location),
            item=refs[(m.product_id, m.variant_id or 0)], actor={"id": m.actor.id, "full_name": m.actor.full_name} if m.actor else None,
            reason=m.reason, reference=m.reference, transfer_id=m.transfer_id, created_at=m.created_at,
        )
        for m in movements
    ]


def _item_search(q: str):
    like = f"%{q.strip()}%"
    return or_(Product.name.ilike(like), Product.sku.ilike(like), ProductVariant.sku.ilike(like))


def movements_query(*, location_id=None, kind=None, q=None, actor_id=None, product_id=None, transfer_id=None,
                    date_from=None, date_to=None):
    stmt = select(StockMovement)
    if location_id:
        stmt = stmt.where(StockMovement.location_id == location_id)
    if kind:
        stmt = stmt.where(StockMovement.kind.in_([k.strip() for k in kind.split(",") if k.strip()]))
    if actor_id:
        stmt = stmt.where(StockMovement.actor_id == actor_id)
    if product_id:
        stmt = stmt.where(StockMovement.product_id == product_id)
    if transfer_id:
        stmt = stmt.where(StockMovement.transfer_id == transfer_id)
    if date_from:
        stmt = stmt.where(StockMovement.created_at >= date_from)
    if date_to:
        stmt = stmt.where(StockMovement.created_at < date_to)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = (
            stmt.join(Product, Product.id == StockMovement.product_id)
            .outerjoin(ProductVariant, ProductVariant.id == StockMovement.variant_id)
            .where(or_(_item_search(q), StockMovement.reference.ilike(like)))
        )
    return stmt


def page_movements(db: Session, stmt, page: int, page_size: int) -> tuple[list[MovementOut], int]:
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = db.scalars(stmt.order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
                      .limit(page_size).offset((page - 1) * page_size)).unique().all()
    return movement_outs(db, list(rows)), int(total)


def _balance_locations(db: Session, keys: list[tuple[int, int]], location_ids: set[int] | None = None) -> dict:
    out: dict[tuple[int, int], list[BalanceLocation]] = {k: [] for k in keys}
    if not keys:
        return out
    stmt = select(B).where(B.product_id.in_({p for p, _ in keys})).order_by(B.location_id)
    if location_ids is not None:
        stmt = stmt.where(B.location_id.in_(location_ids))
    for b in db.scalars(stmt):
        k = (b.product_id, b.variant_id or 0)
        if k in out:
            out[k].append(BalanceLocation(location_id=b.location_id, code=b.location.code, name=b.location.name,
                                          on_hand=b.on_hand, in_transit=b.in_transit))
    return out


def balances_page(db: Session, *, location_id=None, q=None, low_stock=False, page=1, page_size=50) -> tuple[list[BalanceItem], int]:
    """Items that have stock records, with per-location balances."""
    vkey = func.coalesce(B.variant_id, 0)
    grouped = (
        select(B.product_id, vkey.label("vid"), func.sum(B.on_hand).label("on_hand"), func.sum(B.in_transit).label("in_transit"))
        .group_by(B.product_id, vkey)
    )
    if location_id:
        grouped = grouped.having(func.bool_or(B.location_id == location_id))
    g = grouped.subquery()
    stmt = (
        select(g.c.product_id, g.c.vid, g.c.on_hand, g.c.in_transit)
        .join(Product, Product.id == g.c.product_id)
        .outerjoin(ProductVariant, ProductVariant.id == g.c.vid)
    )
    if q and q.strip():
        stmt = stmt.where(_item_search(q))
    if low_stock:
        stmt = stmt.where(g.c.on_hand <= LOW_STOCK)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(Product.name, ProductVariant.sort_order.nulls_first(), g.c.vid)
                      .limit(page_size).offset((page - 1) * page_size)).all()
    keys = [(r[0], r[1]) for r in rows]
    refs = item_refs(db, {(p, v or None) for p, v in keys})
    locs = _balance_locations(db, keys)
    return [
        BalanceItem(item=refs[(p, v)], total_on_hand=int(on), total_in_transit=int(tr), locations=locs[(p, v)])
        for p, v, on, tr in rows
    ], int(total)


def search_items(db: Session, q: str, location_ids: set[int] | None = None, limit: int = 20) -> list[tuple[StockItemRef, list[BalanceLocation]]]:
    """Stock items (variants, or products without variants) matching a SKU or name."""
    like = f"%{q.strip()}%"
    has_variants = exists().where(ProductVariant.product_id == Product.id)
    not_archived = Product.status != ProductStatus.ARCHIVED.value
    prods = db.execute(
        select(Product.id).where(~has_variants, not_archived, or_(Product.sku.ilike(like), Product.name.ilike(like)))
        .order_by(func.upper(Product.sku) != q.strip().upper(), Product.name).limit(limit)
    ).scalars().all()
    vars_ = db.execute(
        select(ProductVariant.product_id, ProductVariant.id).join(Product, Product.id == ProductVariant.product_id)
        .where(not_archived, or_(ProductVariant.sku.ilike(like), Product.name.ilike(like), Product.sku.ilike(like)))
        .order_by(func.upper(ProductVariant.sku) != q.strip().upper(), Product.name, ProductVariant.sort_order).limit(limit)
    ).all()
    keys = [(p, 0) for p in prods] + [(p, v) for p, v in vars_]
    keys = keys[:limit]
    refs = item_refs(db, {(p, v or None) for p, v in keys}, thumbs=True)
    locs = _balance_locations(db, keys, location_ids)
    return [(refs[k], locs[k]) for k in keys]
