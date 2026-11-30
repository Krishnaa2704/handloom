"""Workstream D: business settings, homepage CMS, collections, sitemap feed, migration round trip."""
import os
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import func, inspect, select, text

from app.database import engine
from app.models import AuditLog, Product, SiteSettings
from app.services.site_settings import get_sold_out_policy
from tests.conftest import ADMIN, BACKEND, WORKER, image_bytes
from tests.test_media_ai_enquiries import admin_product

NOW = datetime.now(timezone.utc)


def iso(dt):
    return dt.isoformat()


def audits(db, prefix):
    db.expire_all()
    return db.scalars(select(AuditLog.action).where(AuditLog.action.like(f"{prefix}%"))).all()


# ---------------- settings ----------------
def test_site_is_backwards_compatible_and_created_from_env(client, db):
    r = client.get("/site")
    assert r.status_code == 200
    body = r.json()
    for k in ("whatsapp_number", "store_email", "store_phone", "store_address"):
        assert isinstance(body[k], str)
    assert body["whatsapp_number"] == "919000000000"
    assert body["store_name"] == "Handlooms"
    assert "sold_out_policy" not in body  # public projection stays minimal
    assert db.scalar(select(func.count()).select_from(SiteSettings)) == 1
    client.get("/site")
    assert db.scalar(select(func.count()).select_from(SiteSettings)) == 1


def test_admin_updates_settings_and_site_reflects_it(client, world, db):
    r = client.patch("/admin/settings", headers=ADMIN, json={
        "store_name": "Sri Handlooms", "whatsapp_number": "919876543210", "phone": "+91 98765 43210",
        "email": "Shop@Example.com", "address": "12 Temple Street\nHyderabad", "opening_hours": "Mon-Sat 10:00-20:00",
        "instagram_url": "https://www.instagram.com/srihandlooms/", "youtube_url": "https://youtu.be/abc",
        "announcement_text": "Diwali collection now in store", "sold_out_policy": "demote",
    })
    assert r.status_code == 200, r.text
    assert r.json()["updated_by"]["id"]
    assert r.json()["email"] == "shop@example.com"
    site = client.get("/site").json()
    assert site["store_name"] == "Sri Handlooms" and site["store_phone"] == "+91 98765 43210"
    assert site["store_address"] == "12 Temple Street\nHyderabad"
    assert site["announcement_text"] == "Diwali collection now in store"
    assert get_sold_out_policy(db) == "demote"
    assert audits(db, "site_settings.update") == ["site_settings.update"]
    # Partial update; clearing an optional field.
    r = client.patch("/admin/settings", headers=ADMIN, json={"announcement_text": None})
    assert r.json()["announcement_text"] is None and r.json()["store_name"] == "Sri Handlooms"
    # WhatsApp enquiries use the new number.
    p = admin_product(client, world, publish=True)
    wa = client.post("/enquiries", json={"channel": "whatsapp", "items": [{"product_id": p["id"]}]}).json()
    assert wa["whatsapp_url"].startswith("https://wa.me/919876543210?")


def test_sold_out_policy_defaults_to_show(db):
    assert get_sold_out_policy(db) == "show"


@pytest.mark.parametrize("patch", [
    {"whatsapp_number": "+91 98765 43210"},
    {"whatsapp_number": "abc"},
    {"phone": "call me"},
    {"email": "not-an-email"},
    {"instagram_url": "http://instagram.com/x"},
    {"instagram_url": "https://evil.example.com/x"},
    {"facebook_url": "javascript:alert(1)"},
    {"store_name": "<script>alert(1)</script>"},
    {"announcement_text": "Sale <b>now</b>"},
    {"announcement_text": "two\nlines"},
    {"sold_out_policy": "delete"},
    {"store_name": None},
    {"whatsapp_number": None},
])
def test_settings_validation(client, world, patch):
    r = client.patch("/admin/settings", headers=ADMIN, json=patch)
    assert r.status_code == 422, (patch, r.text)


def test_settings_admin_only(client, world):
    assert client.get("/admin/settings").status_code == 401
    assert client.get("/admin/settings", headers=WORKER).status_code == 403
    assert client.patch("/admin/settings", headers=WORKER, json={"store_name": "Hacked"}).status_code == 403
    assert client.patch("/admin/settings", headers={"Authorization": "Bearer admin"}, json={"store_name": "X Y"}).status_code == 403  # no MFA
    assert client.patch("/admin/settings", headers={"Authorization": "Bearer stranger"}, json={"store_name": "X Y"}).status_code == 403
    assert client.get("/site").json()["store_name"] == "Handlooms"


# ---------------- sections ----------------
def test_default_sections_and_reordering(client, world, db):
    keys = [s["key"] for s in client.get("/homepage").json()["sections"]]
    assert keys[:3] == ["showroom", "promises", "whats_new"] and keys[-1] == "instagram"
    new = [{"key": "whats_new"}, {"key": "showroom", "is_visible": False}, {"key": "wedding", "title": "Festival edit"}]
    r = client.put("/admin/homepage/sections", headers=ADMIN, json={"sections": new})
    assert r.status_code == 200, r.text
    public = client.get("/homepage").json()["sections"]
    assert [s["key"] for s in public][:2] == ["whats_new", "wedding"]
    assert "showroom" not in [s["key"] for s in public]
    assert public[1]["title"] == "Festival edit"
    assert len(public) == len(keys) - 1  # sections left out keep their state
    admin = client.get("/admin/homepage", headers=ADMIN).json()["sections"]
    assert admin[1]["key"] == "showroom" and admin[1]["is_visible"] is False
    assert audits(db, "homepage.sections") == ["homepage.sections.update"]


@pytest.mark.parametrize("body", [
    {"sections": [{"key": "custom_html"}]},
    {"sections": [{"key": "whats_new"}, {"key": "whats_new"}]},
    {"sections": [{"key": "whats_new", "title": "<img src=x onerror=alert(1)>"}]},
    {"sections": []},
])
def test_sections_reject_unknown_keys_and_html(client, world, body):
    assert client.put("/admin/homepage/sections", headers=ADMIN, json=body).status_code == 422


def test_workers_and_guests_cannot_edit_homepage(client, world):
    body = {"sections": [{"key": "whats_new"}]}
    assert client.put("/admin/homepage/sections", json=body).status_code == 401
    assert client.put("/admin/homepage/sections", headers=WORKER, json=body).status_code == 403
    assert client.post("/admin/homepage/banners", headers=WORKER, json={"title": "Sale"}).status_code == 403
    assert client.post("/admin/homepage/instagram", headers=WORKER,
                       json={"url": "https://www.instagram.com/p/ABCDE/"}).status_code == 403
    assert client.get("/admin/homepage", headers=WORKER).status_code == 403


# ---------------- banners ----------------
def banner(client, **kw):
    body = {"title": "Wedding season", "subtitle": "Kanjivaram and Banarasi", "link_path": "/occasions/wedding",
            "link_label": "Explore"} | kw
    r = client.post("/admin/homepage/banners", headers=ADMIN, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_banner_date_windows(client, world, db):
    live = banner(client, title="Live now")
    banner(client, title="Future", starts_at=iso(NOW + timedelta(days=2)))
    banner(client, title="Past", starts_at=iso(NOW - timedelta(days=5)), ends_at=iso(NOW - timedelta(days=1)))
    banner(client, title="Hidden", is_active=False)
    assert [b["title"] for b in client.get("/homepage").json()["banners"]] == ["Live now"]
    statuses = {b["title"]: b["status"] for b in client.get("/admin/homepage", headers=ADMIN).json()["banners"]}
    assert statuses == {"Live now": "live", "Future": "scheduled", "Past": "ended", "Hidden": "hidden"}
    r = client.put(f"/admin/homepage/banners/{live['id']}", headers=ADMIN,
                   json={"title": "Live now", "ends_at": iso(NOW - timedelta(minutes=1)), "starts_at": iso(NOW - timedelta(days=1))})
    assert r.status_code == 200 and r.json()["status"] == "ended"
    assert client.get("/homepage").json()["banners"] == []
    assert "homepage.banner.update" in audits(db, "homepage.banner")


@pytest.mark.parametrize("bad", [
    {"link_path": "https://evil.example.com"},
    {"link_path": "//evil.example.com"},
    {"link_path": "javascript:alert(1)"},
    {"title": "<script>x</script>"},
    {"subtitle": "<b>bold</b>"},
    {"starts_at": iso(NOW), "ends_at": iso(NOW - timedelta(days=1))},
    {"link_path": None, "link_label": "Go"},
])
def test_banner_validation(client, world, bad):
    body = {"title": "Sale", "link_path": "/sarees"} | bad
    assert client.post("/admin/homepage/banners", headers=ADMIN, json=body).status_code == 422


def test_banner_image_upload_visibility_and_delete(client, world, db):
    b = banner(client)
    r = client.post(f"/admin/homepage/banners/{b['id']}/image", headers=ADMIN,
                    files={"file": ("banner.jpg", image_bytes((1600, 600)), "image/jpeg")})
    assert r.status_code == 200, r.text
    assert "sig=" in r.json()["image_url"]  # admin previews are signed
    public = client.get("/homepage").json()["banners"][0]
    assert public["image_url"].startswith("/media/") and "sig=" not in public["image_url"]
    assert client.get(public["image_url"]).status_code == 200
    # Hidden banner: image no longer public.
    client.put(f"/admin/homepage/banners/{b['id']}", headers=ADMIN, json={"title": b["title"], "is_active": False})
    assert client.get(public["image_url"]).status_code == 404
    bad = client.post(f"/admin/homepage/banners/{b['id']}/image", headers=ADMIN,
                      files={"file": ("x.jpg", b"not an image", "image/jpeg")})
    assert bad.status_code == 422
    assert client.delete(f"/admin/homepage/banners/{b['id']}", headers=ADMIN).status_code == 204
    assert client.get("/admin/homepage", headers=ADMIN).json()["banners"] == []
    acts = audits(db, "homepage.banner")
    assert {"homepage.banner.create", "homepage.banner.image", "homepage.banner.delete"} <= set(acts)


def test_banner_reorder(client, world):
    a, b = banner(client, title="First"), banner(client, title="Second")
    r = client.put("/admin/homepage/banners/order", headers=ADMIN, json={"ids": [b["id"], a["id"]]})
    assert r.status_code == 200
    assert [x["title"] for x in client.get("/homepage").json()["banners"]] == ["Second", "First"]
    assert client.put("/admin/homepage/banners/order", headers=ADMIN, json={"ids": [999]}).status_code == 422


# ---------------- Instagram ----------------
@pytest.mark.parametrize("url,expected", [
    ("https://www.instagram.com/reel/C1a2B3c4D5/?igsh=abc", "https://www.instagram.com/reel/C1a2B3c4D5/"),
    ("https://instagram.com/p/ABCDE12", "https://www.instagram.com/p/ABCDE12/"),
    ("https://www.instagram.com/srihandlooms/reel/XYZ123/", "https://www.instagram.com/reel/XYZ123/"),
])
def test_instagram_urls_normalised(client, world, url, expected):
    r = client.post("/admin/homepage/instagram", headers=ADMIN, json={"url": url, "caption": "New Gadwal drapes"})
    assert r.status_code == 201, r.text
    assert r.json()["url"] == expected


@pytest.mark.parametrize("url", [
    "http://www.instagram.com/p/ABCDE/",
    "https://instagram.com.evil.com/p/ABCDE/",
    "https://evil.instagram.com/p/ABCDE/",
    "https://www.youtube.com/watch?v=x",
    "javascript:alert(1)",
    "https://www.instagram.com/",
    "<blockquote class=instagram-media>",
])
def test_instagram_rejects_other_urls(client, world, url):
    assert client.post("/admin/homepage/instagram", headers=ADMIN, json={"url": url}).status_code == 422


def test_instagram_lifecycle(client, world, db):
    r = client.post("/admin/homepage/instagram", headers=ADMIN, json={"url": "https://www.instagram.com/p/ABCDE/"})
    pid = r.json()["id"]
    dup = client.post("/admin/homepage/instagram", headers=ADMIN, json={"url": "https://instagram.com/p/ABCDE"})
    assert dup.status_code == 409
    assert client.post(f"/admin/homepage/instagram/{pid}/image", headers=ADMIN,
                       files={"file": ("t.jpg", image_bytes((800, 800)), "image/jpeg")}).status_code == 200
    post = client.get("/homepage").json()["instagram"][0]
    assert post["thumb_url"].startswith("/media/") and client.get(post["thumb_url"]).status_code == 200
    client.put(f"/admin/homepage/instagram/{pid}", headers=ADMIN,
               json={"url": "https://www.instagram.com/p/ABCDE/", "is_active": False})
    assert client.get("/homepage").json()["instagram"] == []
    assert client.get(post["thumb_url"]).status_code == 404
    assert client.delete(f"/admin/homepage/instagram/{pid}", headers=ADMIN).status_code == 204
    assert {"homepage.instagram.create", "homepage.instagram.image", "homepage.instagram.update",
            "homepage.instagram.delete"} <= set(audits(db, "homepage.instagram"))


# ---------------- collections, sitemap, unavailable products ----------------
def test_fabric_occasion_and_sitemap(client, world):
    p = admin_product(client, world, publish=True, occasion="Wedding")
    draft = admin_product(client, world, name="Draft saree", occasion="Office & day events")
    assert client.get("/materials/mulberry-silk").json()["product_count"] == 1
    assert client.get("/materials/nope").status_code == 404
    occ = client.get("/occasions").json()
    assert occ == [{"slug": "wedding", "name": "Wedding", "count": 1}]  # drafts don't count
    assert client.get("/occasions/wedding").json()["values"] == ["Wedding"]
    assert client.get("/occasions/office-day-events").status_code == 404
    sm = client.get("/sitemap").json()
    assert [x["slug"] for x in sm["products"]] == [p["slug"]]
    assert draft["slug"] not in str(sm)
    assert sm["products"][0]["last_modified"] and sm["products"][0]["image"].startswith("/media/")
    assert [c["slug"] for c in sm["categories"]] == ["kanjivaram-silk"]
    assert [m["slug"] for m in sm["materials"]] == ["mulberry-silk"]
    assert [o["slug"] for o in sm["occasions"]] == ["wedding"]


def test_unpublished_product_is_gone_without_data(client, world):
    p = admin_product(client, world, publish=True)
    client.post(f"/admin/products/{p['id']}/archive", headers=ADMIN)
    r = client.get(f"/products/{p['slug']}")
    assert r.status_code == 410 and r.json()["error"]["code"] == "no_longer_available"
    assert p["name"] not in r.text and p["sku"] not in r.text
    assert client.get("/products/never-existed").status_code == 404
    never = admin_product(client, world, name="Never published")
    assert client.get(f"/products/{never['slug']}").status_code == 404
    assert client.get("/sitemap").json()["products"] == []


# ---------------- migration ----------------
def test_migration_round_trip_with_existing_rows(client, world, db):
    admin_product(client, world, publish=True)
    client.patch("/admin/settings", headers=ADMIN, json={"store_name": "Round Trip"})
    banner(client)
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "alembic"))
    parent = ScriptDirectory.from_config(cfg).get_revision("0006_cms_settings").down_revision
    db.close()
    products_before = None
    with engine.connect() as conn:
        products_before = conn.execute(text("SELECT count(*) FROM products")).scalar()
    try:
        command.downgrade(cfg, parent)
        tables = inspect(engine).get_table_names()
        assert not {"site_settings", "homepage_sections", "homepage_banners", "instagram_posts"} & set(tables)
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM products")).scalar() == products_before
    finally:
        command.upgrade(cfg, "head")
    assert {"site_settings", "homepage_banners"} <= set(inspect(engine).get_table_names())
    assert client.get("/site").json()["store_name"] == "Handlooms"  # recreated from environment defaults
    assert db.scalar(select(func.count(Product.id))) == products_before
