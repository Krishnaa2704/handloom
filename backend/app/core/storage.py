"""Local image storage with validation, normalisation and signed private URLs.

- Files never keep the uploaded filename; keys are random.
- Every upload is decoded and re-encoded with Pillow, which strips metadata and
  rejects corrupt or disguised files.
- Keys are validated against a strict pattern, so path traversal is impossible.
- Production: swap LocalStorage for an S3/Cloudinary implementation with the same methods.
"""
import hashlib
import hmac
import io
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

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


class LocalStorage:
    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root or get_settings().media_root)
        self.root.mkdir(parents=True, exist_ok=True)

    # ---------- paths ----------
    def path_for(self, key: str) -> Path:
        if not KEY_PATTERN.match(key):
            raise AppError(404, "not_found", "File not found")
        path = (self.root / key[:2] / key).resolve()
        if self.root.resolve() not in path.parents:
            raise AppError(404, "not_found", "File not found")
        return path

    def delete(self, *keys: str) -> None:
        for key in keys:
            try:
                self.path_for(key).unlink(missing_ok=True)
            except AppError:
                pass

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

    def _write(self, key: str, data: bytes) -> None:
        path = self.path_for(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)

    def read_image(self, key: str) -> Image.Image:
        return Image.open(self.path_for(key))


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


_storage: LocalStorage | None = None


def get_storage() -> LocalStorage:
    global _storage
    if _storage is None:
        _storage = LocalStorage()
    return _storage
