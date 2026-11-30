"""Storage backends: the GCS adapter is exercised with an in-memory fake client (no network)."""
import io

import pytest
from PIL import Image

from app.core import storage as storage_mod
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.storage import GCSStorage, LocalStorage, MediaStorage, build_storage, signed_media_path
from tests.conftest import ADMIN, WORKER, image_bytes, product_payload


class NotFound(Exception):
    code = 404


class FakeBlob:
    def __init__(self, bucket, name):
        self.bucket, self.name = bucket, name
        self.cache_control = None

    def upload_from_string(self, data, content_type=None, if_generation_match=None):
        if if_generation_match == 0 and self.name in self.bucket.objects:
            raise RuntimeError("412 precondition failed")
        self.bucket.objects[self.name] = (bytes(data), content_type, self.cache_control)

    def download_as_bytes(self):
        if self.name not in self.bucket.objects:
            raise NotFound(self.name)
        return self.bucket.objects[self.name][0]

    def exists(self):
        return self.name in self.bucket.objects

    def delete(self):
        if self.name not in self.bucket.objects:
            raise NotFound(self.name)
        del self.bucket.objects[self.name]


class FakeBucket:
    def __init__(self, name):
        self.name, self.objects = name, {}

    def blob(self, name):
        return FakeBlob(self, name)

    def list_blobs(self, prefix=None):
        return [FakeBlob(self, n) for n in sorted(self.objects) if not prefix or n.startswith(prefix)]


class FakeClient:
    def __init__(self):
        self.buckets = {}

    def bucket(self, name):
        return self.buckets.setdefault(name, FakeBucket(name))


@pytest.fixture
def gcs():
    client = FakeClient()
    return GCSStorage("media-bucket", prefix="media/", client=client), client.buckets["media-bucket"]


def test_gcs_save_read_delete(gcs):
    store, bucket = gcs
    stored = store.save_upload(image_bytes(), "image/jpeg", "C:\\phone\\IMG_01.jpg")
    assert set(bucket.objects) == {
        f"media/{stored.storage_key[:2]}/{stored.storage_key}",
        f"media/{stored.thumb_key[:2]}/{stored.thumb_key}",
    }
    data, content_type, cache = bucket.objects[store.object_name(stored.storage_key)]
    assert content_type == "image/webp" and cache.startswith("private")
    assert Image.open(io.BytesIO(data)).format == "WEBP"
    assert store.exists(stored.thumb_key)
    with store.read_image(stored.storage_key) as img:
        assert img.size == (stored.width, stored.height)
    store.delete(stored.storage_key, stored.thumb_key, stored.storage_key, "../../etc/passwd")
    assert bucket.objects == {}


def test_gcs_lists_only_media_keys(gcs):
    store, bucket = gcs
    stored = store.save_upload(image_bytes(), "image/jpeg", "a.jpg")
    bucket.objects["media/other/readme.txt"] = (b"x", "text/plain", None)
    bucket.objects["elsewhere/" + stored.storage_key] = (b"x", "image/webp", None)
    assert sorted(store.list_keys()) == sorted([stored.storage_key, stored.thumb_key])


def test_gcs_validates_like_local(gcs):
    store, bucket = gcs
    with pytest.raises(AppError) as err:
        store.save_upload(b"<?php echo 1;", "image/jpeg", "x.jpg")
    assert err.value.code == "corrupt_image" and bucket.objects == {}
    for bad in ("../secret.jpg", "a" * 32 + ".png", "AB" * 16 + ".jpg"):
        with pytest.raises(AppError):
            store.object_name(bad)


def test_gcs_missing_object_is_404(gcs):
    store, _ = gcs
    with pytest.raises(AppError) as err:
        store.read_bytes("a" * 32 + ".jpg")
    assert err.value.status_code == 404
    assert not store.exists("a" * 32 + ".jpg")


def test_gcs_never_overwrites(gcs):
    store, _ = gcs
    store._write("b" * 32 + ".jpg", b"one")
    with pytest.raises(RuntimeError):
        store._write("b" * 32 + ".jpg", b"two")


def test_gcs_without_prefix(gcs):
    store = GCSStorage("plain", client=FakeClient())
    assert store.object_name("c" * 32 + "_thumb.jpg") == "cc/" + "c" * 32 + "_thumb.jpg"


def test_backend_selection(monkeypatch):
    s = get_settings()
    assert isinstance(build_storage(), LocalStorage)
    monkeypatch.setattr(storage_mod, "get_settings", lambda: s.model_copy(update={"storage_backend": "gcs", "gcs_bucket": None}))
    with pytest.raises(RuntimeError, match="GCS_BUCKET"):
        build_storage()
    monkeypatch.setattr(storage_mod, "GCSStorage", lambda bucket, prefix, project=None: ("gcs", bucket, prefix))
    monkeypatch.setattr(storage_mod, "get_settings", lambda: s.model_copy(update={"storage_backend": "gcs", "gcs_bucket": "b", "gcs_prefix": "m/"}))
    assert build_storage() == ("gcs", "b", "m/")


def test_media_route_serves_from_gcs_with_signed_urls(client, world, gcs, monkeypatch):
    """Public/private media rules are unchanged when the bytes come from the bucket."""
    store, bucket = gcs
    monkeypatch.setattr(storage_mod, "_storage", store)
    p = client.post("/worker/submissions", headers=WORKER, json=product_payload(world)).json()
    r = client.post(f"/worker/submissions/{p['id']}/images", headers=WORKER,
                    files=[("files", ("a.jpg", image_bytes(), "image/jpeg"))])
    assert r.status_code == 201, r.text
    key = r.json()["images"][0]["url"].split("/media/")[1].split("?")[0]
    assert any(name.endswith(key) for name in bucket.objects)
    assert client.get(f"/media/{key}").status_code == 404  # pending photo, unsigned
    signed = client.get(signed_media_path(key))
    assert signed.status_code == 200 and signed.headers["cache-control"].startswith("private")
    assert Image.open(io.BytesIO(signed.content)).format == "WEBP"
    assert signed.headers["content-type"] == "image/webp"
    bad = signed_media_path(key).replace("sig=", "sig=0")
    assert client.get(bad).status_code == 404
    assert isinstance(store, MediaStorage)
