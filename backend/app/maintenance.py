"""Maintenance commands for the media store.

    python -m app.maintenance orphans                       # dry run: list unreferenced files
    python -m app.maintenance orphans --delete              # delete them (asks to confirm)
    python -m app.maintenance orphans --older-than-days 30  # also list rejected photos older than 30 days
    python -m app.maintenance orphans --older-than-days 30 --delete --yes

An orphan is a stored media key that no product image, homepage banner or
Instagram row references (left behind by a crash between storing a file and
saving its row, or by a failed delete). Files younger than --min-age-minutes
(default 60) are skipped so uploads in progress are never removed.

With --older-than-days N, rejected product photos (rows and files) created more
than N days ago are purged too. Every deletion is written to the audit log.
Works with every storage backend (local, gcs, cloudinary).
"""
import argparse
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .core import audit
from .core.enums import ImageStatus
from .core.storage import MediaStorage, get_storage
from .models import HomepageBanner, InstagramPost, ProductImage, ProductVariant

DEFAULT_MIN_AGE_MINUTES = 60


@dataclass
class OrphanReport:
    orphans: list[str] = field(default_factory=list)
    skipped_recent: list[str] = field(default_factory=list)
    rejected_image_ids: list[int] = field(default_factory=list)
    deleted_keys: list[str] = field(default_factory=list)
    deleted_image_ids: list[int] = field(default_factory=list)


def referenced_keys(db: Session) -> set[str]:
    columns = (
        ProductImage.storage_key, ProductImage.thumb_key, ProductImage.original_key,
        HomepageBanner.image_key, HomepageBanner.thumb_key,
        InstagramPost.image_key, InstagramPost.thumb_key,
    )
    keys: set[str] = set()
    for col in columns:
        keys.update(k for k in db.scalars(select(col).where(col.is_not(None))) if k)
    return keys


def _rejected_images(db: Session, older_than_days: int) -> list[ProductImage]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=older_than_days)
    return list(db.scalars(
        select(ProductImage)
        .where(ProductImage.status == ImageStatus.REJECTED.value, ProductImage.created_at < cutoff)
        .order_by(ProductImage.id)
    ))


def find_orphans(
    db: Session, storage: MediaStorage, min_age_minutes: int = DEFAULT_MIN_AGE_MINUTES
) -> tuple[list[str], list[str]]:
    """(orphans old enough to delete, orphans skipped because they are recent)."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=min_age_minutes)
    objects = list(storage.list_objects())  # list before reading rows: a new upload is never mistaken
    used = referenced_keys(db)
    orphans, recent = [], []
    for key, modified in sorted(objects):
        if key in used:
            continue
        (recent if modified is not None and modified > cutoff else orphans).append(key)
    return orphans, recent


def run_orphans(
    db: Session,
    storage: MediaStorage | None = None,
    *,
    delete: bool = False,
    older_than_days: int | None = None,
    min_age_minutes: int = DEFAULT_MIN_AGE_MINUTES,
) -> OrphanReport:
    storage = storage or get_storage()
    report = OrphanReport()
    rejected = _rejected_images(db, older_than_days) if older_than_days is not None else []
    report.rejected_image_ids = [i.id for i in rejected]
    if delete and rejected:
        keys: list[str] = []
        for img in rejected:
            for v in db.scalars(select(ProductVariant).where(ProductVariant.image_id == img.id)):
                v.image_id = None
            keys += img.stored_keys
            audit.record(db, actor_id=None, action="maintenance.image.purge", entity_type="image", entity_id=img.id,
                         details={"product_id": img.product_id, "kind": img.kind, "reason": "rejected",
                                  "older_than_days": older_than_days})
            db.delete(img)
        db.commit()
        storage.delete(*keys)
        report.deleted_image_ids = [i.id for i in rejected]
        report.deleted_keys += keys

    report.orphans, report.skipped_recent = find_orphans(db, storage, min_age_minutes)
    if delete and report.orphans:
        # Re-check right before deleting, in case a row started using a key meanwhile.
        used = referenced_keys(db)
        doomed = [k for k in report.orphans if k not in used]
        storage.delete(*doomed)
        audit.record(db, actor_id=None, action="maintenance.media.orphans_deleted", entity_type="media",
                     details={"backend": storage.name, "count": len(doomed), "keys": doomed[:500]})
        db.commit()
        report.deleted_keys += doomed
    return report


def _print_list(title: str, items: Iterable, out) -> None:
    items = list(items)
    print(f"{title}: {len(items)}", file=out)
    for item in items:
        print(f"  {item}", file=out)


def main(argv: list[str] | None = None, out=sys.stdout) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.maintenance", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    o = sub.add_parser("orphans", help="list (and optionally delete) unreferenced media files")
    o.add_argument("--delete", action="store_true", help="delete instead of only listing")
    o.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    o.add_argument("--older-than-days", type=int, default=None, metavar="N",
                   help="also purge rejected product photos created more than N days ago")
    o.add_argument("--min-age-minutes", type=int, default=DEFAULT_MIN_AGE_MINUTES,
                   help="never delete files younger than this (default %(default)s)")
    args = parser.parse_args(argv)
    if args.older_than_days is not None and args.older_than_days < 1:
        parser.error("--older-than-days must be at least 1")

    from .database import SessionLocal

    storage = get_storage()
    with SessionLocal() as db:
        if args.delete and not args.yes:
            preview = run_orphans(db, storage, older_than_days=args.older_than_days,
                                  min_age_minutes=args.min_age_minutes)
            print(f"About to delete {len(preview.orphans)} orphaned file(s) and "
                  f"{len(preview.rejected_image_ids)} rejected photo(s) from {storage.name} storage.", file=out)
            if input("Type 'delete' to continue: ").strip() != "delete":
                print("Cancelled; nothing deleted.", file=out)
                return 1
        report = run_orphans(db, storage, delete=args.delete, older_than_days=args.older_than_days,
                             min_age_minutes=args.min_age_minutes)
    _print_list(f"Orphaned files ({storage.name})", report.orphans, out)
    if report.skipped_recent:
        print(f"Skipped {len(report.skipped_recent)} recent file(s) (younger than {args.min_age_minutes} min)", file=out)
    if args.older_than_days is not None:
        _print_list(f"Rejected photos older than {args.older_than_days} days (image ids)", report.rejected_image_ids, out)
    if args.delete:
        print(f"Deleted {len(report.deleted_keys)} file(s) and {len(report.deleted_image_ids)} photo row(s).", file=out)
    else:
        print("Dry run: nothing deleted. Add --delete to remove them.", file=out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
