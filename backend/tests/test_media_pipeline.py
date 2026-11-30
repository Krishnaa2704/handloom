"""Image pipeline (WebP, orientation, colour, metadata), Cloudinary backend and orphan cleanup."""
import io
import os
import random
from datetime import datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from PIL import Image, ImageCms, ImageDraw, ImageFilter
from sqlalchemy import inspect, select, text, update

from app import maintenance
from app.core import storage as storage_mod
from app.core.config import deployment_problems, get_settings
from app.core.errors import AppError
from app.core.storage import CloudinaryStorage, LocalStorage, build_storage, signed_media_path
from app.database import engine
from app.models import AuditLog, HomepageBanner, ProductImage
from tests.conftest import ADMIN, BACKEND, WORKER, image_bytes, product_payload


def photo_like(w=4000, h=3000, seed=7) -> Image.Image:
    """A camera-sized image with gradients, weave lines, soft edges and sensor-like noise."""
    rnd = random.Random(seed)
    img = Image.merge("RGB", (
        Image.linear_gradient("L").resize((w, h)),
        Image.linear_gradient("L").rotate(90).resize((w, h)),
        Image.radial_gradient("L").resize((w, h)),
    ))
    draw = ImageDraw.Draw(img)
    for x in range(0, w, 28):
        draw.line([(x, 0), (x, h)], fill=(170, 30, 80), width=4)
    for y in range(0, h, 90):
        draw.line([(0, y), (w, y)], fill=(200, 160, 40), width=6)
    for _ in range(60):
        x, y, r = rnd.randrange(w), rnd.randrange(h), rnd.randrange(40, 260)
        draw.ellipse([x - r, y - r, x + r, y + r], outline=(20, 90, 60), width=8)
    img = img.filter(ImageFilter.GaussianBlur(1.2))
    return Image.blend(img, Image.effect_noise((w, h), 40).convert("RGB"), 0.10)


def jpeg(img: Image.Image, **kw) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92, **kw)
    return buf.getvalue()


@pytest.fixture
def local(tmp_path):
    return LocalStorage(tmp_path / "media")


def settings_with(monkeypatch, **values):
    s = get_settings().model_copy(update=values)
    monkeypatch.setattr(storage_mod, "get_settings", lambda: s)
    return s


# ---------------- pipeline ----------------
def test_benchmark_camera_photo_compresses(local, caplog):
    data = jpeg(photo_like())
    assert len(data) > 2_000_000  # a realistic phone upload
    caplog.set_level("INFO", logger="handlooms.media")
    stored = local.save_upload(data, "image/jpeg", "IMG_2041.JPG")
    main, thumb = local.read_bytes(stored.storage_key), local.read_bytes(stored.thumb_key)
    assert stored.content_type == "image/webp" and stored.storage_key.endswith(".webp")
    assert (stored.width, stored.height) == (1600, 1200) and stored.file_size == len(main)
    assert len(main) <= 400_000, len(main)
    assert len(thumb) <= 80_000, len(thumb)
    with Image.open(io.BytesIO(thumb)) as t:
        assert t.format == "WEBP" and t.size == (480, 360)
    assert any("main=" in r.getMessage() and "thumb=" in r.getMessage() for r in caplog.records)


def test_exif_orientation_applied_and_metadata_stripped(local):
    img = photo_like(1200, 800)
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90 degrees clockwise on display
    exif[0x010F] = "PhoneMaker"
    exif[0x8825] = {2: (12.0, 58.0, 0.0)}  # GPS
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    stored = local.save_upload(jpeg(img, exif=exif.tobytes(), icc_profile=srgb), "image/jpeg", "p.jpg")
    assert (stored.width, stored.height) == (800, 1200)  # portrait after orientation
    for key in (stored.storage_key, stored.thumb_key):
        with Image.open(io.BytesIO(local.read_bytes(key))) as out:
            assert not out.getexif() and "icc_profile" not in out.info and "xmp" not in out.info
            assert out.mode == "RGB"


def test_small_image_is_not_upscaled_and_colours_stay_faithful(local):
    stored = local.save_upload(image_bytes((900, 1200), color=(194, 24, 91)), "image/jpeg", "s.jpg")
    assert (stored.width, stored.height) == (900, 1200)
    with Image.open(io.BytesIO(local.read_bytes(stored.storage_key))) as out:
        r, g, b = out.convert("RGB").getpixel((20, 600))
    assert abs(r - 194) < 12 and abs(g - 24) < 12 and abs(b - 91) < 12


def test_icc_profile_converted_to_srgb(local, monkeypatch):
    """A tagged image goes through a colour conversion to sRGB; a broken profile is ignored."""
    calls = []
    real = ImageCms.profileToProfile

    def spy(im, src, dst, **kw):
        calls.append(kw.get("outputMode"))
        return real(im, src, dst, **kw)

    monkeypatch.setattr(ImageCms, "profileToProfile", spy)
    img = Image.new("RGB", (600, 600), (40, 160, 90))
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    stored = local.save_upload(jpeg(img, icc_profile=srgb), "image/jpeg", "c.jpg")
    assert calls == ["RGB"]
    with Image.open(io.BytesIO(local.read_bytes(stored.storage_key))) as out:
        assert all(abs(a - b) < 10 for a, b in zip(out.convert("RGB").getpixel((300, 300)), (40, 160, 90)))
    broken = local.save_upload(jpeg(img, icc_profile=b"not a profile" * 10), "image/jpeg", "d.jpg")
    assert broken.content_type == "image/webp"


def test_png_with_transparency_flattened_on_white(local):
    img = Image.new("RGBA", (600, 600), (0, 0, 0, 0))
    img.paste((194, 24, 91, 255), (0, 0, 300, 600))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    stored = local.save_upload(buf.getvalue(), "image/png", "t.png")
    with Image.open(io.BytesIO(local.read_bytes(stored.storage_key))) as out:
        assert out.convert("RGB").getpixel((500, 300)) >= (245, 245, 245)


def test_output_size_settings_are_honoured(local, monkeypatch):
    settings_with(monkeypatch, image_max_px=1000, thumb_max_px=200, image_quality=70)
    stored = local.save_upload(jpeg(photo_like(2000, 1500)), "image/jpeg", "a.jpg")
    assert (stored.width, stored.height) == (1000, 750)
    with Image.open(io.BytesIO(local.read_bytes(stored.thumb_key))) as t:
        assert t.size == (200, 150)


def test_disguised_and_broken_files_rejected(local):
    for data, ctype, name, code in (
        (b"<?php echo 1;", "image/jpeg", "x.jpg", "corrupt_image"),
        (image_bytes()[:400], "image/jpeg", "half.jpg", "corrupt_image"),
        (image_bytes(fmt="GIF"), "image/jpeg", "x.jpg", "unsupported_type"),
        (image_bytes(), "image/svg+xml", "x.svg", "unsupported_type"),
        (image_bytes((200, 200)), "image/jpeg", "tiny.jpg", "image_too_small"),
    ):
        with pytest.raises(AppError) as err:
            local.save_upload(data, ctype, name)
        assert err.value.code == code, (name, err.value.code)
    assert local.list_keys() == []


def test_encoder_failure_is_a_clear_422(local, monkeypatch):
    def boom(*a, **kw):
        raise OSError("encoder error")

    monkeypatch.setattr(storage_mod, "encode_webp", boom)
    with pytest.raises(AppError) as err:
        local.save_upload(image_bytes(), "image/jpeg", "a.jpg")
    assert err.value.status_code == 422 and err.value.code == "image_processing_failed"
    assert local.list_keys() == []


def test_upload_route_422_and_duplicates_still_detected(client, world):
    p = client.post("/admin/products", headers=ADMIN, json=product_payload(world)).json()
    url = f"/admin/products/{p['id']}/images"
    bad = client.post(url, headers=ADMIN, files=[("files", ("x.jpg", b"not an image at all", "image/jpeg"))])
    assert bad.status_code == 422 and "readable image" in bad.text
    data = image_bytes()
    assert client.post(url, headers=ADMIN, files=[("files", ("a.jpg", data, "image/jpeg"))]).status_code == 201
    dup = client.post(url, headers=ADMIN, files=[("files", ("b.jpg", data, "image/jpeg"))])
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "duplicate_image"


def test_media_route_content_types_webp_and_legacy_jpeg(client, world, db):
    p = client.post("/admin/products", headers=ADMIN, json=product_payload(world)).json()
    client.post(f"/admin/products/{p['id']}/images", headers=ADMIN,
                files=[("files", ("a.jpg", image_bytes(), "image/jpeg"))])
    img = db.scalar(select(ProductImage).where(ProductImage.product_id == p["id"]))
    r = client.get(signed_media_path(img.storage_key))
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    # A photo stored before the WebP pipeline keeps its .jpg key and JPEG type.
    store = storage_mod.get_storage()
    legacy = "e" * 32 + ".jpg"
    store._write(legacy, image_bytes())
    db.execute(update(ProductImage).where(ProductImage.id == img.id).values(storage_key=legacy))
    db.commit()
    r = client.get(signed_media_path(legacy))
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    store.delete(legacy)


def test_keep_originals_stores_private_copy(client, world, db, monkeypatch):
    s = get_settings().model_copy(update={"keep_originals": True})
    monkeypatch.setattr("app.services.images.get_settings", lambda: s)
    p = client.post("/admin/products", headers=ADMIN, json=product_payload(world)).json()
    data = jpeg(photo_like(2400, 1800), exif=Image.Exif().tobytes())
    r = client.post(f"/admin/products/{p['id']}/images", headers=ADMIN, files=[("files", ("a.jpg", data, "image/jpeg"))])
    assert r.status_code == 201, r.text
    img = db.scalar(select(ProductImage).where(ProductImage.product_id == p["id"]))
    assert img.original_key and img.original_key.endswith("_orig.jpg")
    store = storage_mod.get_storage()
    with Image.open(io.BytesIO(store.read_bytes(img.original_key))) as orig:
        assert orig.size == (2400, 1800) and not orig.getexif()
    assert "original_key" not in r.text and img.original_key not in r.text
    # Never served, not even with a signature: it is not a storage/thumb key of any row.
    assert client.get(signed_media_path(img.original_key)).status_code == 404
    assert client.delete(f"/admin/images/{img.id}", headers=ADMIN).status_code == 204
    assert not store.exists(img.original_key)


def test_originals_off_by_default(client, world, db):
    p = client.post("/admin/products", headers=ADMIN, json=product_payload(world)).json()
    client.post(f"/admin/products/{p['id']}/images", headers=ADMIN, files=[("files", ("a.jpg", image_bytes(), "image/jpeg"))])
    assert db.scalar(select(ProductImage.original_key)) is None


def test_migration_0008_round_trip(client, world, db):
    p = client.post("/admin/products", headers=ADMIN, json=product_payload(world)).json()
    client.post(f"/admin/products/{p['id']}/images", headers=ADMIN, files=[("files", ("a.jpg", image_bytes(), "image/jpeg"))])
    db.close()
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "alembic"))
    try:
        command.downgrade(cfg, "0005_inventory")
        cols = {c["name"] for c in inspect(engine).get_columns("product_images")}
        assert "original_key" not in cols
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM product_images")).scalar() == 1
    finally:
        command.upgrade(cfg, "head")
    assert "original_key" in {c["name"] for c in inspect(engine).get_columns("product_images")}


# ---------------- Cloudinary ----------------
class FakeCloudinary:
    """In-memory stand-in for CloudinaryClient (no network)."""

    def __init__(self):
        self.assets: dict[str, bytes] = {}
        self.created: dict[str, str] = {}

    def upload(self, data, public_id):
        self.assets[public_id] = bytes(data)
        self.created[public_id] = "2020-01-01T00:00:00Z"

    def destroy(self, public_id):
        self.assets.pop(public_id, None)

    def exists(self, public_id):
        return public_id in self.assets

    def delivery_url(self, public_id, fmt):
        return f"https://res.example/image/authenticated/s--sig--/{public_id}.{fmt}"

    def download_url(self, public_id, fmt, expires_at):
        return f"https://api.example/download?public_id={public_id}&format={fmt}&expires_at={expires_at}"

    def fetch(self, url):
        public_id = url.split("/s--sig--/")[1].rsplit(".", 1)[0]
        return self.assets.get(public_id)

    def list_resources(self, prefix):
        for pid in sorted(self.assets):
            if pid.startswith(prefix):
                with Image.open(io.BytesIO(self.assets[pid])) as im:
                    fmt = {"WEBP": "webp", "JPEG": "jpg"}[im.format]
                yield {"public_id": pid, "format": fmt, "created_at": self.created[pid]}


@pytest.fixture
def cloud():
    fake = FakeCloudinary()
    return CloudinaryStorage("shop", client=fake), fake


def test_cloudinary_save_read_list_delete(cloud):
    store, fake = cloud
    stored = store.save_upload(image_bytes(), "image/jpeg", "a.jpg")
    base = stored.storage_key[:-5]
    assert set(fake.assets) == {f"shop/{base[:2]}/{base}", f"shop/{base[:2]}/{base}_thumb"}
    assert Image.open(io.BytesIO(store.read_bytes(stored.storage_key))).format == "WEBP"
    assert store.exists(stored.thumb_key)
    fake.upload(image_bytes(), "shop/notes/readme")  # foreign asset in the folder is ignored
    assert sorted(store.list_keys()) == sorted([stored.storage_key, stored.thumb_key])
    store.delete(stored.storage_key, stored.thumb_key, "../../x")
    assert set(fake.assets) == {"shop/notes/readme"}
    with pytest.raises(AppError) as err:
        store.read_bytes(stored.storage_key)
    assert err.value.status_code == 404


def test_cloudinary_media_route_redirects_after_visibility_check(client, world, cloud, monkeypatch):
    store, fake = cloud
    monkeypatch.setattr(storage_mod, "_storage", store)
    p = client.post("/worker/submissions", headers=WORKER, json=product_payload(world)).json()
    r = client.post(f"/worker/submissions/{p['id']}/images", headers=WORKER,
                    files=[("files", ("a.jpg", image_bytes(), "image/jpeg"))])
    assert r.status_code == 201, r.text
    key = r.json()["images"][0]["url"].split("/media/")[1].split("?")[0]
    assert client.get(f"/media/{key}", follow_redirects=False).status_code == 404  # pending, unsigned
    private = client.get(signed_media_path(key), follow_redirects=False)
    assert private.status_code == 302
    assert private.headers["cache-control"] == "private, no-store"
    assert private.headers["location"].startswith("https://api.example/download?") and "expires_at=" in private.headers["location"]
    # Approve and publish: the public redirect is cacheable and points at the signed CDN URL.
    img_id = r.json()["images"][0]["id"]
    client.post(f"/worker/submissions/{p['id']}/submit", headers=WORKER)
    assert client.patch(f"/admin/images/{img_id}", headers=ADMIN, json={"status": "approved"}).status_code == 200
    assert client.post(f"/admin/products/{p['id']}/approve", headers=ADMIN).status_code == 200
    assert client.post(f"/admin/products/{p['id']}/publish", headers=ADMIN).status_code == 200
    public = client.get(f"/media/{key}", follow_redirects=False)
    assert public.status_code == 302 and public.headers["cache-control"] == "public, max-age=86400"
    assert public.headers["location"].startswith("https://res.example/image/authenticated/s--sig--/shop/")


def test_cloudinary_backend_selection_and_production_checks(monkeypatch):
    base = get_settings()
    monkeypatch.setattr(storage_mod, "CloudinaryClient", lambda *a: ("client", a))
    s = settings_with(monkeypatch, storage_backend="cloudinary", cloudinary_url="cloudinary://key123:s3cr%2Ft@demo-cloud")
    store = build_storage()
    assert isinstance(store, CloudinaryStorage) and store.client == ("client", ("demo-cloud", "key123", "s3cr/t"))
    assert store.folder == "handlooms"
    assert not [p for p in deployment_problems(s) if "CLOUDINARY" in p]
    s = settings_with(monkeypatch, storage_backend="cloudinary", cloudinary_url=None, cloudinary_cloud_name="c",
                      cloudinary_api_key="k", cloudinary_api_secret="x", cloudinary_folder="pilot")
    assert build_storage().folder == "pilot"
    s = settings_with(monkeypatch, storage_backend="cloudinary", cloudinary_url=None, cloudinary_cloud_name="c",
                      cloudinary_api_key=None, cloudinary_api_secret=None)
    with pytest.raises(RuntimeError, match="CLOUDINARY"):
        build_storage()
    assert any("STORAGE_BACKEND=cloudinary needs" in p for p in deployment_problems(s))
    s = base.model_copy(update={"storage_backend": "cloudinary", "cloudinary_url": "https://not-a-cloudinary-url"})
    assert any("STORAGE_BACKEND=cloudinary needs" in p for p in deployment_problems(s))
    assert "s3cr" not in repr(base.model_copy(update={"cloudinary_url": "cloudinary://k:s3cr@c"}))


def test_cloudinary_client_builds_signed_urls_offline():
    """The real SDK adapter signs URLs locally (no network needed for URL building)."""
    client = storage_mod.CloudinaryClient("demo-cloud", "123456", "not-a-real-secret")
    url = client.delivery_url("shop/ab/" + "ab" * 16, "webp")
    assert url.startswith("https://res.cloudinary.com/demo-cloud/image/authenticated/s--")
    assert url.endswith("/shop/ab/" + "ab" * 16 + ".webp")
    dl = client.download_url("shop/ab/" + "ab" * 16, "webp", 2_000_000_000)
    assert "expires_at=2000000000" in dl and "signature=" in dl and "not-a-real-secret" not in dl + url


# ---------------- orphan cleanup ----------------
def _age(store: LocalStorage, key: str, minutes: int):
    path = store.path_for(key)
    t = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).timestamp()
    os.utime(path, (t, t))


def test_orphans_dry_run_then_delete(client, world, db, local):
    p = client.post("/admin/products", headers=ADMIN, json=product_payload(world)).json()
    kept = local.save_bytes(image_bytes())
    banner = local.save_bytes(image_bytes(color=(10, 20, 30)))
    orphan = local.save_bytes(image_bytes(color=(90, 20, 30)))
    fresh = local.save_bytes(image_bytes(color=(90, 90, 30)))
    db.add(ProductImage(product_id=p["id"], storage_key=kept.storage_key, thumb_key=kept.thumb_key,
                        content_type="image/webp", file_size=1, width=1, height=1, checksum="x"))
    db.add(HomepageBanner(title="Sale", image_key=banner.storage_key, thumb_key=banner.thumb_key))
    db.commit()
    for k in kept.keys + banner.keys + orphan.keys:
        _age(local, k, 120)
    (local.root / "ab").mkdir(exist_ok=True)
    (local.root / "ab" / "notes.txt").write_text("not media")

    report = maintenance.run_orphans(db, local)
    assert sorted(report.orphans) == sorted(orphan.keys)
    assert sorted(report.skipped_recent) == sorted(fresh.keys)
    assert all(local.exists(k) for k in orphan.keys) and not report.deleted_keys

    report = maintenance.run_orphans(db, local, delete=True)
    assert sorted(report.deleted_keys) == sorted(orphan.keys)
    assert not any(local.exists(k) for k in orphan.keys)
    assert all(local.exists(k) for k in kept.keys + banner.keys + fresh.keys)
    log = db.scalar(select(AuditLog).where(AuditLog.action == "maintenance.media.orphans_deleted"))
    assert log is not None and log.details["count"] == 2 and log.actor_id is None


def test_purge_rejected_images_older_than(client, world, db, local):
    p = client.post("/admin/products", headers=ADMIN, json=product_payload(world)).json()
    rows = {}
    for name, status, days in (("old_rej", "rejected", 40), ("new_rej", "rejected", 5), ("old_ok", "approved", 40)):
        st = local.save_bytes(image_bytes(color=(len(name) * 20, days, 50)))
        img = ProductImage(product_id=p["id"], storage_key=st.storage_key, thumb_key=st.thumb_key, status=status,
                           content_type="image/webp", file_size=1, width=1, height=1, checksum=name,
                           created_at=datetime.now(timezone.utc) - timedelta(days=days))
        db.add(img)
        rows[name] = (img, st)
    db.commit()
    preview = maintenance.run_orphans(db, local, older_than_days=30)
    assert preview.rejected_image_ids == [rows["old_rej"][0].id] and not preview.deleted_keys
    report = maintenance.run_orphans(db, local, delete=True, older_than_days=30)
    assert report.deleted_image_ids == [rows["old_rej"][0].id]
    assert not any(local.exists(k) for k in rows["old_rej"][1].keys)
    assert all(local.exists(k) for k in rows["new_rej"][1].keys + rows["old_ok"][1].keys)
    db.expire_all()
    assert db.get(ProductImage, rows["old_rej"][0].id) is None
    assert db.scalar(select(AuditLog).where(AuditLog.action == "maintenance.image.purge")).entity_id == str(rows["old_rej"][0].id)


def test_orphans_with_cloudinary_and_cli(db, cloud, monkeypatch):
    store, fake = cloud
    orphan = store.save_bytes(image_bytes())
    monkeypatch.setattr(maintenance, "get_storage", lambda: store)
    out = io.StringIO()
    assert maintenance.main(["orphans"], out=out) == 0
    text_out = out.getvalue()
    assert orphan.storage_key in text_out and "Dry run" in text_out and len(fake.assets) == 2
    monkeypatch.setattr("builtins.input", lambda *_: "no")
    assert maintenance.main(["orphans", "--delete"], out=io.StringIO()) == 1 and len(fake.assets) == 2
    assert maintenance.main(["orphans", "--delete", "--yes"], out=io.StringIO()) == 0
    assert fake.assets == {}
