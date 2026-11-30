"""Homepage CMS: a fixed registry of sections (order, visibility, optional heading),
admin-managed banners with date windows, and Instagram post links.

Images reuse the product image pipeline (decode, re-encode, strip metadata,
random keys). Banner images are public only while the banner is live;
Instagram thumbnails while the post is active. Admins preview with signed URLs.
"""
from datetime import datetime, timezone

from fastapi import Request, UploadFile
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from ..core import audit
from ..core.errors import AppError, conflict, not_found, unprocessable
from ..core.security import CurrentUser
from ..core.storage import get_storage, public_media_path, signed_media_path
from ..models import HomepageBanner, HomepageSection, InstagramPost
from ..schemas.site import (
    HOMEPAGE_SECTIONS,
    SECTION_KEYS,
    BannerAdmin,
    BannerIn,
    BannerPublic,
    HomepageAdmin,
    HomepagePublic,
    InstagramAdmin,
    InstagramIn,
    InstagramPublic,
    OrderIn,
    SectionAdmin,
    SectionPublic,
    SectionsUpdate,
)
from .images import read_limited

SECTION_LABELS = dict(HOMEPAGE_SECTIONS)
MAX_PUBLIC_BANNERS = 6
MAX_PUBLIC_INSTAGRAM = 12
MAX_BANNERS = 50
MAX_INSTAGRAM = 100


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------- sections ----------------
def section_states(db: Session) -> list[SectionAdmin]:
    """Every registry section in display order. Stored rows decide order and visibility;
    a section with no row yet (e.g. newly added to the registry) sits after its
    registry predecessor and is visible. Rows for unknown keys are ignored."""
    rows = {r.key: r for r in db.scalars(select(HomepageSection)) if r.key in SECTION_LABELS}
    order = [r.key for r in sorted(rows.values(), key=lambda r: (r.position, r.id))]
    for idx, key in enumerate(SECTION_KEYS):
        if key in rows:
            continue
        prev = next((SECTION_KEYS[j] for j in range(idx - 1, -1, -1) if SECTION_KEYS[j] in order), None)
        order.insert(order.index(prev) + 1 if prev else 0, key)
    return [
        SectionAdmin(
            key=key, label=SECTION_LABELS[key], position=pos,
            is_visible=rows[key].is_visible if key in rows else True,
            title=rows[key].title if key in rows else None,
        )
        for pos, key in enumerate(order)
    ]


def update_sections(db: Session, data: SectionsUpdate, actor: CurrentUser, request: Request | None) -> list[SectionAdmin]:
    given = {s.key for s in data.sections}
    rest = [s for s in section_states(db) if s.key not in given]
    final = [(s.key, s.is_visible, s.title) for s in data.sections] + [(s.key, s.is_visible, s.title) for s in rest]
    rows = {r.key: r for r in db.scalars(select(HomepageSection))}
    for pos, (key, visible, title) in enumerate(final):
        row = rows.get(key)
        if row is None:
            row = HomepageSection(key=key)
            db.add(row)
        row.position, row.is_visible, row.title = pos, visible, title
    audit.record(
        db, actor_id=actor.id, action="homepage.sections.update", entity_type="homepage", entity_id="sections",
        details={"order": [k for k, _, _ in final], "hidden": [k for k, v, _ in final if not v],
                 "titles": {k: t for k, _, t in final if t}},
        request=request,
    )
    db.commit()
    return section_states(db)


# ---------------- shared image handling ----------------
async def _store_single_image(files: list[UploadFile]) -> tuple:
    if len(files) != 1:
        raise AppError(422, "one_file", "Choose one image")
    f = files[0]
    data = await read_limited(f)
    return get_storage().save_upload(data, f.content_type, f.filename)


def _public(key: str | None) -> str | None:
    return public_media_path(key) if key else None


def _signed(key: str | None) -> str | None:
    return signed_media_path(key) if key else None


def media_visibility(db: Session, key: str) -> bool | None:
    """None if `key` isn't a homepage image; otherwise whether it may be served publicly."""
    b = db.scalar(select(HomepageBanner).where(or_(HomepageBanner.image_key == key, HomepageBanner.thumb_key == key)))
    if b is not None:
        return banner_status(b, utcnow()) == "live"
    p = db.scalar(select(InstagramPost).where(or_(InstagramPost.image_key == key, InstagramPost.thumb_key == key)))
    if p is not None:
        return p.is_active
    return None


def _next_position(db: Session, model) -> int:
    return (db.scalar(select(func.max(model.position))) or 0) + 1


def _reorder(db: Session, model, data: OrderIn) -> list[int]:
    rows = list(db.scalars(select(model).order_by(model.position, model.id)))
    by_id = {r.id: r for r in rows}
    if len(set(data.ids)) != len(data.ids) or set(data.ids) - set(by_id):
        raise unprocessable("The list contains unknown or repeated items", code="invalid_order")
    order = list(data.ids) + [r.id for r in rows if r.id not in data.ids]
    for pos, rid in enumerate(order):
        by_id[rid].position = pos
    return order


# ---------------- banners ----------------
def banner_status(b: HomepageBanner, now: datetime) -> str:
    if not b.is_active:
        return "hidden"
    if b.starts_at is not None and b.starts_at > now:
        return "scheduled"
    if b.ends_at is not None and b.ends_at <= now:
        return "ended"
    return "live"


def _live_banners(now: datetime):
    return and_(
        HomepageBanner.is_active.is_(True),
        or_(HomepageBanner.starts_at.is_(None), HomepageBanner.starts_at <= now),
        or_(HomepageBanner.ends_at.is_(None), HomepageBanner.ends_at > now),
    )


def banner_public(b: HomepageBanner) -> BannerPublic:
    return BannerPublic(
        id=b.id, title=b.title, subtitle=b.subtitle, link_path=b.link_path, link_label=b.link_label,
        image_url=_public(b.image_key), thumb_url=_public(b.thumb_key),
        image_width=b.image_width, image_height=b.image_height, image_alt=b.image_alt,
    )


def banner_admin(b: HomepageBanner, now: datetime | None = None) -> BannerAdmin:
    return BannerAdmin(
        id=b.id, title=b.title, subtitle=b.subtitle, link_path=b.link_path, link_label=b.link_label,
        image_url=_signed(b.image_key), thumb_url=_signed(b.thumb_key),
        image_width=b.image_width, image_height=b.image_height, image_alt=b.image_alt,
        starts_at=b.starts_at, ends_at=b.ends_at, is_active=b.is_active, position=b.position,
        status=banner_status(b, now or utcnow()), created_at=b.created_at, updated_at=b.updated_at,
    )


def get_banner(db: Session, banner_id: int) -> HomepageBanner:
    b = db.get(HomepageBanner, banner_id)
    if b is None:
        raise not_found("Banner")
    return b


BANNER_FIELDS = ("title", "subtitle", "link_path", "link_label", "image_alt", "starts_at", "ends_at", "is_active")


def _audit_value(v):
    return v.isoformat() if isinstance(v, datetime) else v


def create_banner(db: Session, data: BannerIn, actor: CurrentUser, request: Request | None) -> HomepageBanner:
    if (db.scalar(select(func.count(HomepageBanner.id))) or 0) >= MAX_BANNERS:
        raise conflict(f"There can be at most {MAX_BANNERS} banners. Delete old ones first.", "too_many_banners")
    b = HomepageBanner(**{f: getattr(data, f) for f in BANNER_FIELDS}, position=_next_position(db, HomepageBanner),
                       created_by_id=actor.id, updated_by_id=actor.id)
    db.add(b)
    db.flush()
    audit.record(db, actor_id=actor.id, action="homepage.banner.create", entity_type="homepage_banner", entity_id=b.id,
                 details={f: _audit_value(getattr(data, f)) for f in BANNER_FIELDS}, request=request)
    db.commit()
    db.refresh(b)
    return b


def update_banner(db: Session, b: HomepageBanner, data: BannerIn, actor: CurrentUser, request: Request | None) -> HomepageBanner:
    changes = {}
    for f in BANNER_FIELDS:
        old, new = getattr(b, f), getattr(data, f)
        if old != new:
            changes[f] = [_audit_value(old), _audit_value(new)]
            setattr(b, f, new)
    if changes:
        b.updated_by_id = actor.id
        audit.record(db, actor_id=actor.id, action="homepage.banner.update", entity_type="homepage_banner",
                     entity_id=b.id, details={"changes": changes}, request=request)
        db.commit()
        db.refresh(b)
    return b


async def set_banner_image(db: Session, b: HomepageBanner, files: list[UploadFile], actor: CurrentUser,
                           request: Request | None) -> HomepageBanner:
    stored = await _store_single_image(files)
    old = [k for k in (b.image_key, b.thumb_key) if k]
    try:
        b.image_key, b.thumb_key = stored.storage_key, stored.thumb_key
        b.image_width, b.image_height = stored.width, stored.height
        b.updated_by_id = actor.id
        audit.record(db, actor_id=actor.id, action="homepage.banner.image", entity_type="homepage_banner",
                     entity_id=b.id, details={"replaced": bool(old), "width": stored.width, "height": stored.height},
                     request=request)
        db.commit()
    except Exception:
        db.rollback()
        get_storage().delete(stored.storage_key, stored.thumb_key)
        raise
    get_storage().delete(*old)
    db.refresh(b)
    return b


def remove_banner_image(db: Session, b: HomepageBanner, actor: CurrentUser, request: Request | None) -> HomepageBanner:
    old = [k for k in (b.image_key, b.thumb_key) if k]
    if not old:
        return b
    b.image_key = b.thumb_key = None
    b.image_width = b.image_height = None
    b.updated_by_id = actor.id
    audit.record(db, actor_id=actor.id, action="homepage.banner.image_remove", entity_type="homepage_banner",
                 entity_id=b.id, request=request)
    db.commit()
    get_storage().delete(*old)
    db.refresh(b)
    return b


def delete_banner(db: Session, b: HomepageBanner, actor: CurrentUser, request: Request | None) -> None:
    keys = [k for k in (b.image_key, b.thumb_key) if k]
    audit.record(db, actor_id=actor.id, action="homepage.banner.delete", entity_type="homepage_banner",
                 entity_id=b.id, details={"title": b.title}, request=request)
    db.delete(b)
    db.commit()
    get_storage().delete(*keys)


def reorder_banners(db: Session, data: OrderIn, actor: CurrentUser, request: Request | None) -> None:
    order = _reorder(db, HomepageBanner, data)
    audit.record(db, actor_id=actor.id, action="homepage.banner.reorder", entity_type="homepage",
                 entity_id="banners", details={"order": order}, request=request)
    db.commit()


# ---------------- Instagram ----------------
def instagram_public(p: InstagramPost) -> InstagramPublic:
    return InstagramPublic(id=p.id, url=p.url, caption=p.caption, thumb_url=_public(p.thumb_key),
                           image_width=p.image_width, image_height=p.image_height)


def instagram_admin(p: InstagramPost) -> InstagramAdmin:
    return InstagramAdmin(id=p.id, url=p.url, caption=p.caption, thumb_url=_signed(p.thumb_key),
                          image_width=p.image_width, image_height=p.image_height, is_active=p.is_active,
                          position=p.position, created_at=p.created_at, updated_at=p.updated_at)


def get_instagram(db: Session, post_id: int) -> InstagramPost:
    p = db.get(InstagramPost, post_id)
    if p is None:
        raise not_found("Instagram link")
    return p


INSTAGRAM_FIELDS = ("url", "caption", "is_active")


def _ensure_unique_url(db: Session, url: str, exclude_id: int | None = None) -> None:
    q = select(InstagramPost.id).where(InstagramPost.url == url)
    if exclude_id:
        q = q.where(InstagramPost.id != exclude_id)
    if db.scalar(q):
        raise conflict("This Instagram link is already on the homepage list", "duplicate_url")


def create_instagram(db: Session, data: InstagramIn, actor: CurrentUser, request: Request | None) -> InstagramPost:
    if (db.scalar(select(func.count(InstagramPost.id))) or 0) >= MAX_INSTAGRAM:
        raise conflict(f"There can be at most {MAX_INSTAGRAM} Instagram links. Delete old ones first.", "too_many_posts")
    _ensure_unique_url(db, data.url)
    p = InstagramPost(**{f: getattr(data, f) for f in INSTAGRAM_FIELDS}, position=_next_position(db, InstagramPost),
                      created_by_id=actor.id, updated_by_id=actor.id)
    db.add(p)
    db.flush()
    audit.record(db, actor_id=actor.id, action="homepage.instagram.create", entity_type="instagram_post",
                 entity_id=p.id, details={f: getattr(data, f) for f in INSTAGRAM_FIELDS}, request=request)
    db.commit()
    db.refresh(p)
    return p


def update_instagram(db: Session, p: InstagramPost, data: InstagramIn, actor: CurrentUser, request: Request | None) -> InstagramPost:
    _ensure_unique_url(db, data.url, exclude_id=p.id)
    changes = {}
    for f in INSTAGRAM_FIELDS:
        old, new = getattr(p, f), getattr(data, f)
        if old != new:
            changes[f] = [old, new]
            setattr(p, f, new)
    if changes:
        p.updated_by_id = actor.id
        audit.record(db, actor_id=actor.id, action="homepage.instagram.update", entity_type="instagram_post",
                     entity_id=p.id, details={"changes": changes}, request=request)
        db.commit()
        db.refresh(p)
    return p


async def set_instagram_image(db: Session, p: InstagramPost, files: list[UploadFile], actor: CurrentUser,
                              request: Request | None) -> InstagramPost:
    stored = await _store_single_image(files)
    old = [k for k in (p.image_key, p.thumb_key) if k]
    try:
        p.image_key, p.thumb_key = stored.storage_key, stored.thumb_key
        p.image_width, p.image_height = stored.width, stored.height
        p.updated_by_id = actor.id
        audit.record(db, actor_id=actor.id, action="homepage.instagram.image", entity_type="instagram_post",
                     entity_id=p.id, details={"replaced": bool(old)}, request=request)
        db.commit()
    except Exception:
        db.rollback()
        get_storage().delete(stored.storage_key, stored.thumb_key)
        raise
    get_storage().delete(*old)
    db.refresh(p)
    return p


def remove_instagram_image(db: Session, p: InstagramPost, actor: CurrentUser, request: Request | None) -> InstagramPost:
    old = [k for k in (p.image_key, p.thumb_key) if k]
    if not old:
        return p
    p.image_key = p.thumb_key = None
    p.image_width = p.image_height = None
    p.updated_by_id = actor.id
    audit.record(db, actor_id=actor.id, action="homepage.instagram.image_remove", entity_type="instagram_post",
                 entity_id=p.id, request=request)
    db.commit()
    get_storage().delete(*old)
    db.refresh(p)
    return p


def delete_instagram(db: Session, p: InstagramPost, actor: CurrentUser, request: Request | None) -> None:
    keys = [k for k in (p.image_key, p.thumb_key) if k]
    audit.record(db, actor_id=actor.id, action="homepage.instagram.delete", entity_type="instagram_post",
                 entity_id=p.id, details={"url": p.url}, request=request)
    db.delete(p)
    db.commit()
    get_storage().delete(*keys)


def reorder_instagram(db: Session, data: OrderIn, actor: CurrentUser, request: Request | None) -> None:
    order = _reorder(db, InstagramPost, data)
    audit.record(db, actor_id=actor.id, action="homepage.instagram.reorder", entity_type="homepage",
                 entity_id="instagram", details={"order": order}, request=request)
    db.commit()


# ---------------- assembled views ----------------
def public_homepage(db: Session) -> HomepagePublic:
    now = utcnow()
    banners = db.scalars(
        select(HomepageBanner).where(_live_banners(now))
        .order_by(HomepageBanner.position, HomepageBanner.id).limit(MAX_PUBLIC_BANNERS)
    )
    posts = db.scalars(
        select(InstagramPost).where(InstagramPost.is_active.is_(True))
        .order_by(InstagramPost.position, InstagramPost.id).limit(MAX_PUBLIC_INSTAGRAM)
    )
    return HomepagePublic(
        sections=[SectionPublic(key=s.key, title=s.title) for s in section_states(db) if s.is_visible],
        banners=[banner_public(b) for b in banners],
        instagram=[instagram_public(p) for p in posts],
    )


def admin_homepage(db: Session) -> HomepageAdmin:
    now = utcnow()
    banners = db.scalars(select(HomepageBanner).order_by(HomepageBanner.position, HomepageBanner.id))
    posts = db.scalars(select(InstagramPost).order_by(InstagramPost.position, InstagramPost.id))
    return HomepageAdmin(
        sections=section_states(db),
        banners=[banner_admin(b, now) for b in banners],
        instagram=[instagram_admin(p) for p in posts],
    )
