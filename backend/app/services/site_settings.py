"""Business settings: one database row, created from environment defaults on first read.

Admins edit it from the console; `/site` and the WhatsApp links read from it,
so contact details change without a deployment.
"""
import re

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from ..core import audit
from ..core.config import get_settings
from ..core.errors import unprocessable
from ..core.security import CurrentUser
from ..models import SiteSettings, User
from ..models.site import SITE_SETTINGS_ID, SOLD_OUT_POLICIES
from ..schemas.common import UserRef
from ..schemas.site import REQUIRED_SETTINGS, PublicSiteInfo, SiteSettingsOut, SiteSettingsPatch

FALLBACK_WHATSAPP = "919000000000"


def _clip(v: str | None, n: int) -> str | None:
    v = (v or "").strip()
    return v[:n] if v else None


def _env_defaults() -> dict:
    s = get_settings()
    digits = re.sub(r"\D", "", s.whatsapp_number or "")
    return {
        "id": SITE_SETTINGS_ID,
        "store_name": _clip(s.store_name, 80) or "Handlooms",
        "whatsapp_number": digits[:15] if len(digits) >= 8 else FALLBACK_WHATSAPP,
        "phone": _clip(s.store_phone, 32),
        "email": _clip(s.store_email, 255),
        "address": _clip(s.store_address, 300),
        "opening_hours": _clip(s.store_hours, 300),
        "sold_out_policy": "show",
    }


def get_site_settings(db: Session) -> SiteSettings:
    """The settings row. The first call creates it from the environment (safe under concurrency)."""
    row = db.get(SiteSettings, SITE_SETTINGS_ID)
    if row is None:
        db.execute(pg_insert(SiteSettings).values(**_env_defaults()).on_conflict_do_nothing(index_elements=["id"]))
        db.commit()
        row = db.get(SiteSettings, SITE_SETTINGS_ID)
    return row


def _peek(db: Session | None) -> SiteSettings | None:
    """Read the row without creating it (for code paths that must not write)."""
    if db is None:
        return None
    return db.scalar(select(SiteSettings).where(SiteSettings.id == SITE_SETTINGS_ID))


def get_sold_out_policy(db: Session) -> str:
    """'show' (default), 'demote' or 'hide': how sold-out sarees appear in public listings.

    Read-only and cheap; the catalogue code calls this to apply the policy.
    """
    policy = db.scalar(select(SiteSettings.sold_out_policy).where(SiteSettings.id == SITE_SETTINGS_ID))
    return policy if policy in SOLD_OUT_POLICIES else "show"


def whatsapp_contact(db: Session | None) -> tuple[str, str]:
    """(wa.me number, store name) for pre-filled chats; environment values until settings exist."""
    row = _peek(db)
    if row is not None:
        return row.whatsapp_number, row.store_name
    d = _env_defaults()
    return d["whatsapp_number"], d["store_name"]


def settings_out(db: Session, row: SiteSettings) -> SiteSettingsOut:
    by = db.get(User, row.updated_by_id) if row.updated_by_id else None
    return SiteSettingsOut(
        store_name=row.store_name, whatsapp_number=row.whatsapp_number, phone=row.phone, email=row.email,
        address=row.address, opening_hours=row.opening_hours, instagram_url=row.instagram_url,
        facebook_url=row.facebook_url, youtube_url=row.youtube_url, announcement_text=row.announcement_text,
        sold_out_policy=row.sold_out_policy, updated_at=row.updated_at,
        updated_by=UserRef(id=by.id, full_name=by.full_name, email=by.email) if by else None,
    )


def public_site_info(db: Session) -> PublicSiteInfo:
    row = get_site_settings(db)
    return PublicSiteInfo(
        whatsapp_number=row.whatsapp_number,
        store_email=row.email or "",
        store_phone=row.phone or "",
        store_address=row.address or "",
        store_name=row.store_name,
        opening_hours=row.opening_hours,
        instagram_url=row.instagram_url,
        facebook_url=row.facebook_url,
        youtube_url=row.youtube_url,
        announcement_text=row.announcement_text,
    )


def update_site_settings(
    db: Session, data: SiteSettingsPatch, actor: CurrentUser, request: Request | None
) -> SiteSettings:
    row = get_site_settings(db)
    errors = [
        {"field": f, "message": "This can't be empty"}
        for f in sorted(data.model_fields_set & REQUIRED_SETTINGS)
        if getattr(data, f) is None
    ]
    if errors:
        raise unprocessable("Some fields are missing or invalid", details=errors)
    changes: dict[str, list] = {}
    for field in sorted(data.model_fields_set):
        new = getattr(data, field)
        new = str(new).lower() if field == "email" and new is not None else new
        old = getattr(row, field)
        if new != old:
            changes[field] = [old, new]
            setattr(row, field, new)
    if changes:
        row.updated_by_id = actor.id
        audit.record(db, actor_id=actor.id, action="site_settings.update", entity_type="site_settings",
                     entity_id=row.id, details={"changes": changes}, request=request)
        db.commit()
        db.refresh(row)
    return row
