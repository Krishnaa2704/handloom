"""CSV stock import: upload -> preview (nothing saved) -> explicit confirm (all rows or none).

Columns (header row required, any order, extra columns ignored): sku, location_code, quantity.
Modes:
- count:   quantity is the physically counted number; the balance is set to it
           (an opening_count movement records the difference).
- receipt: quantity is added to the balance (receipt movements).

The preview returns a token derived from the file and the balances it was checked
against. Confirming with a stale token (stock moved since the preview) is refused.
"""
import csv
import hashlib
import io

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import audit
from ..core.errors import conflict, unprocessable
from ..core.security import CurrentUser
from ..models import Location
from . import inventory as inv

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
MAX_QTY = 100000
REQUIRED = ("sku", "location_code", "quantity")


def parse(db: Session, raw: bytes, mode: str) -> tuple[list[dict], list[inv.Line]]:
    """Validate every row. Returns preview rows and, for valid rows, the lines to apply."""
    if len(raw) > MAX_BYTES:
        raise unprocessable("The file is larger than 2 MB. Split it into smaller files.", "file_too_large")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise unprocessable("Save the file as CSV (UTF-8) and upload it again.", "invalid_csv")
    reader = csv.reader(io.StringIO(text))
    try:
        header = [h.strip().lower() for h in next(reader)]
    except StopIteration:
        raise unprocessable("The file is empty.", "invalid_csv")
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        raise unprocessable(f"Missing column(s): {', '.join(missing)}. Expected: sku, location_code, quantity.", "invalid_csv")
    idx = {c: header.index(c) for c in REQUIRED}
    raw_rows = []
    for n, rec in enumerate(reader, start=2):  # row 1 is the header
        if not any(cell.strip() for cell in rec):
            continue
        cell = lambda c: rec[idx[c]].strip() if idx[c] < len(rec) else ""  # noqa: E731
        raw_rows.append((n, cell("sku"), cell("location_code").upper(), cell("quantity")))
        if len(raw_rows) > MAX_ROWS:
            raise unprocessable(f"More than {MAX_ROWS} rows. Split the file.", "too_many_rows")
    if not raw_rows:
        raise unprocessable("The file has no data rows.", "invalid_csv")

    resolved = inv.resolve_skus(db, [r[1] for r in raw_rows if r[1]])
    locations = {l.code: l for l in db.scalars(select(Location).where(Location.code.in_({r[2] for r in raw_rows})))}
    items = [v for v in resolved.values() if not isinstance(v, str)]
    balances = inv.current_balances(db, {l.id for l in locations.values()}, items)

    rows, lines, seen = [], [], {}
    for n, sku, code, qty_text in raw_rows:
        errors = []
        item = resolved.get(sku.upper()) if sku else "SKU is empty"
        if isinstance(item, str) or item is None:
            errors.append(item or "Unknown SKU")
            item = None
        loc = locations.get(code)
        if not code:
            errors.append("Location code is empty")
        elif loc is None:
            errors.append(f"Unknown location code {code}")
        elif not loc.is_active:
            errors.append(f"Location {code} is inactive")
            loc = None
        try:
            qty = int(qty_text)
            if qty < (0 if mode == "count" else 1) or qty > MAX_QTY:
                errors.append("Quantity must be 0 or more" if mode == "count" else "Quantity must be 1 or more")
        except ValueError:
            qty = None
            errors.append(f"Quantity '{qty_text}' is not a whole number")
        if item and loc:
            key = (loc.id, *item.key)
            if key in seen:
                errors.append(f"Duplicate of row {seen[key]} (same SKU and location)")
            else:
                seen[key] = n
        current = new = None
        if item and loc:
            b = balances.get((loc.id, *item.key))
            current = b.on_hand if b else 0
            if qty is not None:
                new = qty if mode == "count" else current + qty
        rows.append({"row": n, "sku": sku, "location_code": code, "quantity": qty, "item": item.ref() if item else None,
                     "current_on_hand": current, "new_on_hand": new, "errors": errors})
        if not errors:
            if mode == "count":
                lines.append(inv.Line(loc.id, item, "opening_count", set_to=qty, expected_on_hand=current, row=n,
                                      reason="CSV stock count"))
            else:
                lines.append(inv.Line(loc.id, item, "receipt", delta=qty, row=n, reason="CSV receipt import"))
    return rows, lines


def token(raw: bytes, mode: str, rows: list[dict]) -> str:
    h = hashlib.sha256(raw)
    h.update(mode.encode())
    for r in rows:
        h.update(f"|{r['row']}:{r['current_on_hand']}".encode())
    return h.hexdigest()[:32]


def preview(db: Session, raw: bytes, mode: str) -> dict:
    rows, _ = parse(db, raw, mode)
    errors = sum(1 for r in rows if r["errors"])
    return {"mode": mode, "rows": rows, "total_rows": len(rows), "error_rows": errors, "ok": errors == 0,
            "preview_token": token(raw, mode, rows)}


def confirm(db: Session, raw: bytes, mode: str, preview_token: str, key: str, actor: CurrentUser,
            request: Request | None) -> tuple[int, bool]:
    rows, lines = parse(db, raw, mode)
    for i, ln in enumerate(lines):
        ln.key = inv._key(key, i + 1)
    replay = inv.find_replay(db, key, lines, actor.id) if len(lines) == len(rows) else None
    if replay is not None:
        return len(replay), True
    bad = [r for r in rows if r["errors"]]
    if bad:
        raise unprocessable("Fix the rows with errors and preview again. Nothing was saved.", "import_invalid",
                            [{"field": f"row {r['row']}", "message": "; ".join(r["errors"])} for r in bad])
    if token(raw, mode, rows) != preview_token:
        raise conflict("Stock or the file changed since the preview. Preview again before confirming.", "stock_changed")
    movements, replayed = inv.run_idempotent(
        db, key, lines, actor,
        lambda ms: audit.record(db, actor_id=actor.id, action=f"inventory.import.{mode}", entity_type="inventory",
                                details={"rows": len(ms), "sha256": hashlib.sha256(raw).hexdigest()}, request=request),
    )
    return len(movements), replayed

