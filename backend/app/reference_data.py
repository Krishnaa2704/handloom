"""Load standard reference lists into an empty production database (safe to re-run).

    python -m app.reference_data            # weaves, fabrics, colours, locations, homepage layout

Unlike `app.seed`, this never adds sample sarees, demo users, enquiries or stock. It only adds
items that don't exist yet (matched by name or code), never changes or removes anything, and
writes one audit-log entry. Admins can then edit or deactivate any of it in the staff console.
"""
import argparse
import logging

from sqlalchemy import func, select

from .database import SessionLocal
from .models import AuditLog, Category, Color, Location, Material
from .core.text import slugify
from .seed import CATEGORIES, COLORS, MATERIALS, seed_site_content

LOCATIONS = [("SHOP", "Main Shop", "shop"), ("WH", "Warehouse", "warehouse")]

log = logging.getLogger("handlooms.reference_data")


def _missing(db, model, names: list[str]) -> list[str]:
    existing = {n.lower() for n in db.scalars(select(model.name))}
    return [n for n in names if n.lower() not in existing]


def load(db) -> dict[str, int]:
    added = {"weaves": 0, "fabrics": 0, "colours": 0, "locations": 0}
    start = (db.scalar(select(func.max(Category.sort_order))) or 0) + 1
    new = set(_missing(db, Category, [n for n, _, _ in CATEGORIES]))
    for i, (name, region, desc) in enumerate(CATEGORIES):
        if name in new:
            db.add(Category(name=name, slug=slugify(name), region=region, description=desc, sort_order=start + i))
            added["weaves"] += 1
    new = set(_missing(db, Material, [n for n, _ in MATERIALS]))
    for name, desc in MATERIALS:
        if name in new:
            db.add(Material(name=name, slug=slugify(name), description=desc))
            added["fabrics"] += 1
    new = set(_missing(db, Color, [n for n, _ in COLORS]))
    for name, hex_ in COLORS:
        if name in new:
            db.add(Color(name=name, slug=slugify(name), hex=hex_))
            added["colours"] += 1
    codes = {c.upper() for c in db.scalars(select(Location.code))}
    for code, name, kind in LOCATIONS:
        if code not in codes:
            db.add(Location(code=code, name=name, kind=kind))
            added["locations"] += 1
    db.add(AuditLog(actor_id=None, action="reference_data.load", entity_type="system", details=added))
    db.commit()
    seed_site_content(db)  # settings row + homepage sections, only if missing
    return added


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args()
    with SessionLocal() as db:
        added = load(db)
    print("Added: " + ", ".join(f"{v} {k}" for k, v in added.items()) + " (existing items left unchanged).")


if __name__ == "__main__":
    main()
