"""Image storage with validation, normalisation and signed private URLs.

- Files never keep the uploaded filename; keys are random.
- Every upload is decoded and re-encoded with Pillow, which strips metadata and
  rejects corrupt or disguised files.
- Keys are validated against a strict pattern, so path traversal is impossible.
- `MediaStorage` does all of that once; a backend only stores and fetches bytes:
  `LocalStorage` (a folder, MEDIA_ROOT) or `GCSStorage` (a private Google Cloud
  Storage bucket). Pick one with STORAGE_BACKEND=local|gcs.
- Browsers never talk to the bucket: `/media/{key}` keeps checking publish status
  or the HMAC-signed URL, then streams the bytes. Public images are cacheable, so a
  CDN in front of the site serves repeat views.
"""
import hashlib
import hmac
import io
import re
import secrets
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi.responses import FileResponse, Response
from PIL import Image, ImageOps, UnidentifiedImageError

from .config import get_settings
from .errors import AppError

ALLOWED_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
KEY_PATTERN = re.compile(r"^[a-f0-9]{32}(?:_thumb)?\.(?:jpg|webp)$")
MAIN_MAX_EDGE = 2000
THUMB_MAX_EDGE = 640

Image.MAX_IMAGE_PIXELS = 60_000_000  # decompression-bomb guard


@dataclass
class StoredImage:
    storage_key: str
    thumb_key: str
    content_type: str
    file_size: int
    width: int
    height: int
    checksum: str
    original_filename: str | None


def safe_display_name(filename: str | None) -> str | None:
    if not filename:
        return None
    name = Path(filename.replace("\\", "/")).name
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name)[:120]
    return name or None


def validate_key(key: str) -> str:
    if not KEY_PATTERN.match(key):
        raise AppError(404, "not_found", "File not found")
    return key


class MediaStorage(ABC):
    """Validation and image processing; subclasses store and fetch bytes by key."""

    name: str

    # ---------- backend operations ----------
    @abstractmethod
    def _write(self, key: str, data: bytes) -> None: ...

    @abstractmethod
    def read_bytes(self, key: str) -> bytes:
        """Return the stored bytes; raise a 404 AppError if missing."""

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def _delete(self, key: str) -> None: ...

    def delete(self, *keys: str) -> None:
        for key in keys:
            try:
                self._delete(validate_key(key))
            except AppError:
                pass

    def read_image(self, key: str) -> Image.Image:
        return Image.open(io.BytesIO(self.read_bytes(key)))

    def response(self, key: str, headers: dict[str, str]) -> Response:
        """An HTTP response with the image (the caller has already checked access)."""
        return Response(self.read_bytes(key), media_type="image/jpeg", headers=headers)

    # ---------- write ----------
    def save_upload(self, data: bytes, declared_type: str | None, filename: str | None) -> StoredImage:
        settings = get_settings()
        if not data:
            raise AppError(422, "empty_file", "The file is empty")
        if len(data) > settings.max_upload_bytes:
            raise AppError(413, "file_too_large", f"Images must be {settings.max_upload_mb} MB or smaller")
        if declared_type not in ALLOWED_TYPES:
            raise AppError(415, "unsupported_type", "Upload a JPEG, PNG or WebP image")
        ext = Path(filename or "").suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise AppError(415, "unsupported_extension", "File name must end in .jpg, .jpeg, .png or .webp")
        return self.save_bytes(data, original_filename=safe_display_name(filename))

    def save_bytes(self, data: bytes, original_filename: str | None = None) -> StoredImage:
        settings = get_settings()
        try:
            with Image.open(io.BytesIO(data)) as probe:
                probe.verify()
            img = Image.open(io.BytesIO(data))
            if img.format not in {"JPEG", "PNG", "WEBP"}:
                raise AppError(415, "unsupported_type", "Upload a JPEG, PNG or WebP image")
            img = ImageOps.exif_transpose(img)
            img.load()
        except AppError:
            raise
        except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
            raise AppError(422, "corrupt_image", "This file is not a readable image")

        w, h = img.size
        if min(w, h) < settings.min_image_px:
            raise AppError(
                422, "image_too_small", f"Images must be at least {settings.min_image_px}px on the shortest side"
            )
        if max(w, h) > settings.max_image_px:
            raise AppError(422, "image_too_large", f"Images must be at most {settings.max_image_px}px on the longest side")

        img = img.convert("RGB")
        main = img.copy()
        main.thumbnail((MAIN_MAX_EDGE, MAIN_MAX_EDGE), Image.Resampling.LANCZOS)
        thumb = img.copy()
        thumb.thumbnail((THUMB_MAX_EDGE, THUMB_MAX_EDGE), Image.Resampling.LANCZOS)

        base = secrets.token_hex(16)
        storage_key = f"{base}.jpg"
        thumb_key = f"{base}_thumb.jpg"
        main_bytes = self._encode(main)
        self._write(storage_key, main_bytes)
        self._write(thumb_key, self._encode(thumb))
        return StoredImage(
            storage_key=storage_key,
            thumb_key=thumb_key,
            content_type="image/jpeg",
            file_size=len(main_bytes),
            width=main.width,
            height=main.height,
            checksum=hashlib.sha256(data).hexdigest(),
            original_filename=original_filename,
        )

    def _encode(self, img: Image.Image) -> bytes:
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=86, optimize=True, progressive=True)
        return buf.getvalue()



class LocalStorage(MediaStorage):
    """Files under MEDIA_ROOT/<first two key characters>/<key>."""

    name = "local"

    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root or get_settings().media_root)
        self.root.mkdir(parents=True, exist_ok=True)

    def path_for(self, key: str) -> Path:
        validate_key(key)
        path = (self.root / key[:2] / key).resolve()
        if self.root.resolve() not in path.parents:
            raise AppError(404, "not_found", "File not found")
        return path

    def _write(self, key: str, data: bytes) -> None:
        path = self.path_for(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)

    def read_bytes(self, key: str) -> bytes:
        path = self.path_for(key)
        if not path.exists():
            raise AppError(404, "not_found", "File not found")
        return path.read_bytes()

    def exists(self, key: str) -> bool:
        return self.path_for(key).exists()

    def _delete(self, key: str) -> None:
        self.path_for(key).unlink(missing_ok=True)

    def read_image(self, key: str) -> Image.Image:
        return Image.open(self.path_for(key))

    def response(self, key: str, headers: dict[str, str]) -> Response:
        path = self.path_for(key)
        if not path.exists():
            raise AppError(404, "not_found", "File not found")
        return FileResponse(path, media_type="image/jpeg", headers=headers)


class GCSStorage(MediaStorage):
    """A private Google Cloud Storage bucket (STORAGE_BACKEND=gcs, GCS_BUCKET=...).

    Objects live at <GCS_PREFIX><first two key characters>/<key>. Keep the bucket
    private (uniform bucket-level access, public access prevention on); the API's
    service account needs roles/storage.objectAdmin on it. Credentials come from
    the runtime service account (Application Default Credentials), never a key file.
    `google-cloud-storage` is imported only when this backend is used.
    """

    name = "gcs"

    def __init__(self, bucket: str, prefix: str = "", client: Any = None, project: str | None = None) -> None:
        if client is None:
            from google.cloud import storage as gcs  # lazy: only needed in the cloud

            client = gcs.Client(project=project)
        self.bucket = client.bucket(bucket)
        self.prefix = prefix.strip("/") + "/" if prefix.strip("/") else ""

    def object_name(self, key: str) -> str:
        validate_key(key)
        return f"{self.prefix}{key[:2]}/{key}"

    def _blob(self, key: str):
        return self.bucket.blob(self.object_name(key))

    def _write(self, key: str, data: bytes) -> None:
        blob = self._blob(key)
        blob.cache_control = "private, max-age=0"
        # if_generation_match=0: create only, never overwrite an existing object.
        blob.upload_from_string(data, content_type="image/jpeg", if_generation_match=0)

    def read_bytes(self, key: str) -> bytes:
        try:
            return self._blob(key).download_as_bytes()
        except Exception as exc:
            if _is_not_found(exc):
                raise AppError(404, "not_found", "File not found") from exc
            raise

    def exists(self, key: str) -> bool:
        return bool(self._blob(key).exists())

    def _delete(self, key: str) -> None:
        try:
            self._blob(key).delete()
        except Exception as exc:
            if not _is_not_found(exc):
                raise


def _is_not_found(exc: Exception) -> bool:
    return getattr(exc, "code", None) == 404 or type(exc).__name__ == "NotFound"


# ---------- signed URLs for private media ----------
def _signature(key: str, expires: int) -> str:
    secret = get_settings().media_signing_secret.encode()
    return hmac.new(secret, f"{key}:{expires}".encode(), hashlib.sha256).hexdigest()[:40]


def signed_media_path(key: str) -> str:
    expires = int(time.time()) + get_settings().media_url_ttl_seconds
    # Round to 10 minutes so URLs stay cacheable in the browser for a while.
    expires = expires - expires % 600 + 600
    return f"/media/{key}?exp={expires}&sig={_signature(key, expires)}"


def public_media_path(key: str) -> str:
    return f"/media/{key}"


def verify_signature(key: str, exp: int | None, sig: str | None) -> bool:
    if exp is None or not sig or exp < int(time.time()):
        return False
    return hmac.compare_digest(_signature(key, exp), sig)


_storage: MediaStorage | None = None


def build_storage() -> MediaStorage:
    settings = get_settings()
    if settings.storage_backend == "gcs":
        if not settings.gcs_bucket:
            raise RuntimeError("STORAGE_BACKEND=gcs needs GCS_BUCKET")
        return GCSStorage(settings.gcs_bucket, settings.gcs_prefix, project=settings.gcs_project)
    return LocalStorage()


def get_storage() -> MediaStorage:
    global _storage
    if _storage is None:
        _storage = build_storage()
    return _storage
