"""Stock transfers between locations.

    draft --dispatch--> dispatched --receive--> received
      \\--cancel--> cancelled          (cancel only from draft)

Dispatch deducts the units at the source (transfer_out movements) and records them as
in transit at the destination, where they are not available. Receive moves them into
on-hand at the destination (transfer_in movements). Repeating the action that already
happened is a no-op, so a retried request never moves stock twice.
"""
from datetime import datetime, timezone

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import audit
from ..core.enums import MovementKind as K, TransferStatus as T
from ..core.errors import AppError, conflict, not_found
from ..core.security import CurrentUser
from ..models import StockTransfer, StockTransferItem
from ..schemas.inventory import TransferItemOut, TransferOut
from ..services.serializers import user_ref
from . import inventory as inv


def transfer_out(db: Session, t: StockTransfer) -> TransferOut:
    refs = inv.item_refs(db, {(i.product_id, i.variant_id) for i in t.items})
    return TransferOut(
        id=t.id, reference=t.reference, status=t.status, from_location=inv.location_ref(t.from_location),
        to_location=inv.location_ref(t.to_location), note=t.note,
        items=[TransferItemOut(id=i.id, item=refs[(i.product_id, i.variant_id or 0)], quantity=i.quantity) for i in t.items],
        total_units=sum(i.quantity for i in t.items), created_by=user_ref(t.created_by), created_at=t.created_at,
        dispatched_by=user_ref(t.dispatched_by), dispatched_at=t.dispatched_at, received_by=user_ref(t.received_by),
        received_at=t.received_at, cancelled_by=user_ref(t.cancelled_by), cancelled_at=t.cancelled_at,
    )


def get_transfer(db: Session, transfer_id: int, *, lock: bool = False) -> StockTransfer:
    stmt = select(StockTransfer).where(StockTransfer.id == transfer_id).execution_options(populate_existing=True)
    if lock:
        stmt = stmt.with_for_update(of=StockTransfer)
    t = db.scalar(stmt)
    if t is None:
        raise not_found("Transfer")
    return t


def _items(db: Session, data_items) -> list[StockTransferItem]:
    items = inv._resolve_lines(db, [i.sku for i in data_items])
    return [StockTransferItem(product_id=items[i.sku.upper()].product_id, variant_id=items[i.sku.upper()].variant_id,
                              quantity=i.quantity) for i in data_items]


def create_transfer(db: Session, data, actor: CurrentUser, request: Request | None) -> tuple[StockTransfer, bool]:
    if data.idempotency_key:
        existing = db.scalar(select(StockTransfer).where(StockTransfer.idempotency_key == data.idempotency_key))
        if existing is not None:
            if existing.created_by_id != actor.id:
                raise conflict("This request key was already used", "idempotency_conflict")
            return existing, True
    src = inv.get_location(db, data.from_location_id)
    dst = inv.get_location(db, data.to_location_id)
    t = StockTransfer(from_location_id=src.id, to_location_id=dst.id, note=data.note, status=T.DRAFT.value,
                      idempotency_key=data.idempotency_key, created_by_id=actor.id)
    t.items = _items(db, data.items)
    db.add(t)
    db.flush()
    audit.record(db, actor_id=actor.id, action="inventory.transfer.create", entity_type="stock_transfer", entity_id=t.id,
                 details={"from": src.code, "to": dst.code, "units": sum(i.quantity for i in t.items)}, request=request)
    db.commit()
    return get_transfer(db, t.id), False


def update_transfer(db: Session, transfer_id: int, data, actor: CurrentUser, request: Request | None) -> StockTransfer:
    t = get_transfer(db, transfer_id, lock=True)
    if t.status != T.DRAFT:
        raise conflict("Only draft transfers can be edited", "invalid_transition")
    new_items = _items(db, data.items)
    t.items = []
    db.flush()  # remove old lines first so the per-item unique index never sees duplicates
    t.items = new_items
    t.note = data.note
    audit.record(db, actor_id=actor.id, action="inventory.transfer.update", entity_type="stock_transfer", entity_id=t.id,
                 details={"units": sum(i.quantity for i in new_items)}, request=request)
    db.commit()
    return get_transfer(db, t.id)


def _item(db: Session, i: StockTransferItem, refs) -> inv.Item:
    r = refs[(i.product_id, i.variant_id or 0)]
    return inv.Item(i.product_id, i.variant_id, r.sku, r.product_name, r.variant_name, r.product_status)


def _transition(db, transfer_id, actor, request, *, target: T, allowed_from: T):
    t = get_transfer(db, transfer_id, lock=True)  # serialises concurrent actions on one transfer
    if t.status == target:
        db.rollback()
        return get_transfer(db, transfer_id)  # retried request: already done
    if t.status != allowed_from:
        raise AppError(409, "invalid_transition", f"A {t.status} transfer can't be {target.value}")
    return t


def dispatch(db: Session, transfer_id: int, actor: CurrentUser, request: Request | None) -> StockTransfer:
    t = _transition(db, transfer_id, actor, request, target=T.DISPATCHED, allowed_from=T.DRAFT)
    if t.status == T.DISPATCHED:
        return t
    inv.get_location(db, t.from_location_id)
    inv.get_location(db, t.to_location_id)
    refs = inv.item_refs(db, {(i.product_id, i.variant_id) for i in t.items})
    lines = []
    for i in t.items:
        item = _item(db, i, refs)
        lines.append(inv.Line(t.from_location_id, item, K.TRANSFER_OUT.value, delta=-i.quantity,
                              reference=t.reference, transfer_id=t.id))
        lines.append(inv.Line(t.to_location_id, item, None, transit_delta=i.quantity))
    inv.apply_lines(db, lines, actor.id)
    t.status, t.dispatched_at, t.dispatched_by_id = T.DISPATCHED.value, datetime.now(timezone.utc), actor.id
    audit.record(db, actor_id=actor.id, action="inventory.transfer.dispatch", entity_type="stock_transfer", entity_id=t.id,
                 details={"units": sum(i.quantity for i in t.items)}, request=request)
    db.commit()
    return get_transfer(db, t.id)


def receive(db: Session, transfer_id: int, actor: CurrentUser, request: Request | None) -> StockTransfer:
    t = _transition(db, transfer_id, actor, request, target=T.RECEIVED, allowed_from=T.DISPATCHED)
    if t.status == T.RECEIVED:
        return t
    refs = inv.item_refs(db, {(i.product_id, i.variant_id) for i in t.items})
    lines = [inv.Line(t.to_location_id, _item(db, i, refs), K.TRANSFER_IN.value, delta=i.quantity,
                      transit_delta=-i.quantity, reference=t.reference, transfer_id=t.id) for i in t.items]
    inv.apply_lines(db, lines, actor.id)
    t.status, t.received_at, t.received_by_id = T.RECEIVED.value, datetime.now(timezone.utc), actor.id
    audit.record(db, actor_id=actor.id, action="inventory.transfer.receive", entity_type="stock_transfer", entity_id=t.id,
                 details={"units": sum(i.quantity for i in t.items)}, request=request)
    db.commit()
    return get_transfer(db, t.id)


def cancel(db: Session, transfer_id: int, actor: CurrentUser, request: Request | None) -> StockTransfer:
    t = _transition(db, transfer_id, actor, request, target=T.CANCELLED, allowed_from=T.DRAFT)
    if t.status == T.CANCELLED:
        return t
    t.status, t.cancelled_at, t.cancelled_by_id = T.CANCELLED.value, datetime.now(timezone.utc), actor.id
    audit.record(db, actor_id=actor.id, action="inventory.transfer.cancel", entity_type="stock_transfer", entity_id=t.id,
                 request=request)
    db.commit()
    return get_transfer(db, t.id)
