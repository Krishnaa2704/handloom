"""Image storage with validation, normalisation and signed private URLs.

- Files never keep the uploaded filename; keys are random.
- Every upload is decoded and re-encoded with Pillow, which strips metadata and
  rejects corrupt or disguised files.
- Keys are validated against a strict pattern, so path traversal is impossible.
- New uploads are stored as WebP (main image long edge <= IMAGE_MAX_PX, thumbnail
  <= THUMB_MAX_PX), oriented from EXIF, converted to sRGB, with no metadata.
  Older JPEG keys keep working and are served as image/jpeg.
- `MediaStorage` does all of that once; a backend only stores and fetches bytes:
  `LocalStorage` (a folder, MEDIA_ROOT), `GCSStorage` (a private Google Cloud
  Storage bucket) or `CloudinaryStorage` (authenticated Cloudinary assets).
  Pick one with STORAGE_BACKEND=local|gcs|cloudinary.
- `/media/{key}` always checks publish status or the HMAC-signed URL first. Local
  and GCS stream the bytes; Cloudinary redirects to a signed Cloudinary URL.
"""
import hashlib
import hmac
import io
import logging
import re
import secrets
import time
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi.responses import FileResponse, RedirectResponse, Response
from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

from .config import get_settings
from .errors import AppError

logger = logging.getLogger("handlooms.media")

ALLOWED_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
# <32 hex>[_thumb|_orig].<jpg|webp>. Older uploads are JPEG; new ones are WebP.
KEY_PATTERN = re.compile(r"^[a-f0-9]{32}(?:_thumb|_orig)?\.(?:jpg|webp)$")
CONTENT_TYPES = {".jpg": "image/jpeg", ".webp": "image/webp"}
ORIGINAL_QUALITY = 92

Image.MAX_IMAGE_PIXELS = 60_000_000  # decompression-bomb guard
_SRGB = ImageCms.createProfile("sRGB")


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
    # Private full-resolution copy (KEEP_ORIGINALS=true); never served publicly.
    original_key: str | None = None

    @property
    def keys(self) -> list[str]:
        return [k for k in (self.storage_key, self.thumb_key, self.original_key) if k]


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


def content_type_for(key: str) -> str:
    return CONTENT_TYPES.get(Path(key).suffix, "application/octet-stream")


# ---------- image processing ----------
def _to_srgb(img: Image.Image) -> Image.Image:
    """RGB pixels in sRGB: flatten transparency on white, convert from an embedded ICC profile."""
    icc = img.info.get("icc_profile")
    if img.mode == "CMYK" and icc:
        try:
            return ImageCms.profileToProfile(img, ImageCms.ImageCmsProfile(io.BytesIO(icc)), _SRGB, outputMode="RGB")
        except (ImageCms.PyCMSError, OSError, ValueError):
            return img.convert("RGB")
    if img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        flat = Image.new("RGB", rgba.size, (255, 255, 255))
        flat.paste(rgba, mask=rgba.getchannel("A"))
        img = flat
    elif img.mode != "RGB":
        img = img.convert("RGB")
    if icc:
        try:
            img = ImageCms.profileToProfile(img, ImageCms.ImageCmsProfile(io.BytesIO(icc)), _SRGB, outputMode="RGB")
        except (ImageCms.PyCMSError, OSError, ValueError):
            pass  # unusable profile (e.g. grayscale): keep the pixels as they are
    return img


def _fit(img: Image.Image, max_edge: int) -> Image.Image:
    out = img.copy()
    out.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS, reducing_gap=3.0)
    return out


def _clean(img: Image.Image) -> Image.Image:
    """A copy carrying pixels only: no EXIF, ICC, XMP or comments reach the encoder."""
    clean = Image.new("RGB", img.size)
    clean.paste(img)
    return clean


def encode_webp(img: Image.Image, quality: int) -> bytes:
    buf = io.BytesIO()
    # method trades CPU time for size: 6 is smallest but ~2x slower than 4 for a few % gain,
    # which matters on small shared CPUs (free hosting). Tunable with IMAGE_WEBP_METHOD.
    _clean(img).save(buf, format="WEBP", quality=quality, method=get_settings().image_webp_method)
    return buf.getvalue()


def encode_original(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    _clean(img).save(buf, format="JPEG", quality=ORIGINAL_QUALITY, optimize=True, subsampling=0)
    return buf.getvalue()


def decode_image(data: bytes) -> Image.Image:
    """Decode and validate an uploaded image; 415/422 AppError for anything else."""
    settings = get_settings()
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
        img = Image.open(io.BytesIO(data))
        if img.format not in {"JPEG", "PNG", "WEBP"}:
            raise AppError(415, "unsupported_type", "Upload a JPEG, PNG or WebP image")
        w, h = img.size  # header only: reject oversize images before decoding the pixels
        if max(w, h) > settings.max_image_px:
            raise AppError(422, "image_too_large", f"Images must be at most {settings.max_image_px}px on the longest side")
        icc = img.info.get("icc_profile")
        img = ImageOps.exif_transpose(img)
        img.load()
        if icc:
            img.info["icc_profile"] = icc
    except AppError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise AppError(422, "corrupt_image", "This file is not a readable image")
    w, h = img.size
    if min(w, h) < settings.min_image_px:
        raise AppError(422, "image_too_small", f"Images must be at least {settings.min_image_px}px on the shortest side")
    return img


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

    @abstractmethod
    def list_objects(self) -> Iterator[tuple[str, datetime | None]]:
        """Every stored media key with its last-modified time (None if unknown).

        Only names matching the key pattern are returned, so foreign objects in a
        shared bucket or folder are never touched by cleanup.
        """

    def list_keys(self) -> list[str]:
        return [key for key, _ in self.list_objects()]

    def delete(self, *keys: str) -> None:
        for key in keys:
            if not key:
                continue
            try:
                self._delete(validate_key(key))
            except AppError:
                pass

    def read_image(self, key: str) -> Image.Image:
        return Image.open(io.BytesIO(self.read_bytes(key)))

    def response(self, key: str, headers: dict[str, str], public: bool = False) -> Response:
        """An HTTP response with the image (the caller has already checked access)."""
        return Response(self.read_bytes(key), media_type=content_type_for(key), headers=headers)

    # ---------- write ----------
    def save_upload(
        self, data: bytes, declared_type: str | None, filename: str | None, keep_original: bool = False
    ) -> StoredImage:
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
        return self.save_bytes(data, original_filename=safe_display_name(filename), keep_original=keep_original)

    def save_bytes(self, data: bytes, original_filename: str | None = None, keep_original: bool = False) -> StoredImage:
        """Decode, orient, convert to sRGB, resize and store as WebP (main + thumbnail).

        The checksum is of the uploaded bytes, so duplicate detection works on what the
        phone sent, not on the re-encoded output.
        """
        settings = get_settings()
        img = decode_image(data)
        try:
            img = _to_srgb(img)
            main = _fit(img, settings.image_max_px)
            thumb = _fit(main, settings.thumb_max_px)
            main_bytes = encode_webp(main, settings.image_quality)
            thumb_bytes = encode_webp(thumb, settings.thumb_quality)
            original_bytes = encode_original(img) if keep_original else None
        except (OSError, ValueError, MemoryError) as exc:
            logger.warning("image processing failed: %s", type(exc).__name__)
            raise AppError(422, "image_processing_failed", "This image could not be processed. Try another photo or export it as JPEG.")

        base = secrets.token_hex(16)
        stored = StoredImage(
            storage_key=f"{base}.webp",
            thumb_key=f"{base}_thumb.webp",
            content_type="image/webp",
            file_size=len(main_bytes),
            width=main.width,
            height=main.height,
            checksum=hashlib.sha256(data).hexdigest(),
            original_filename=original_filename,
            original_key=f"{base}_orig.jpg" if original_bytes is not None else None,
        )
        written: list[str] = []
        try:
            for key, blob in ((stored.storage_key, main_bytes), (stored.thumb_key, thumb_bytes),
                              (stored.original_key, original_bytes)):
                if key and blob is not None:
                    self._write(key, blob)
                    written.append(key)
        except Exception:
            self.delete(*written)
            raise
        logger.info(
            "image stored: upload=%d B %dx%d -> main=%d B %dx%d, thumb=%d B%s",
            len(data), img.width, img.height, len(main_bytes), main.width, main.height, len(thumb_bytes),
            f", original={len(original_bytes)} B" if original_bytes is not None else "",
        )
        return stored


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

    def list_objects(self) -> Iterator[tuple[str, datetime | None]]:
        if not self.root.exists():
            return
        for path in self.root.glob("*/*"):
            if path.is_file() and KEY_PATTERN.match(path.name) and path.parent.name == path.name[:2]:
                yield path.name, datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)

    def response(self, key: str, headers: dict[str, str], public: bool = False) -> Response:
        path = self.path_for(key)
        if not path.exists():
            raise AppError(404, "not_found", "File not found")
        return FileResponse(path, media_type=content_type_for(key), headers=headers)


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
        blob.upload_from_string(data, content_type=content_type_for(key), if_generation_match=0)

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


    def list_objects(self) -> Iterator[tuple[str, datetime | None]]:
        for blob in self.bucket.list_blobs(prefix=self.prefix or None):
            key = blob.name.rsplit("/", 1)[-1]
            if KEY_PATTERN.match(key) and blob.name == self.object_name(key):
                yield key, getattr(blob, "updated", None)


class CloudinaryClient:
    """The few Cloudinary SDK calls the storage backend needs (SDK imported lazily).

    Credentials are passed on every call instead of the SDK's global config, and
    are never logged. Tests replace this class with an in-memory fake.
    """

    def __init__(self, cloud_name: str, api_key: str, api_secret: str) -> None:
        import cloudinary  # noqa: F401  (lazy: only needed with STORAGE_BACKEND=cloudinary)
        import cloudinary.api
        import cloudinary.exceptions
        import cloudinary.uploader
        import cloudinary.utils

        self._sdk = cloudinary
        self._auth = {"cloud_name": cloud_name, "api_key": api_key, "api_secret": api_secret}

    def upload(self, data: bytes, public_id: str) -> None:
        self._sdk.uploader.upload(
            io.BytesIO(data), public_id=public_id, type="authenticated", resource_type="image",
            overwrite=False, unique_filename=False, use_filename=False, filename=public_id.rsplit("/", 1)[-1],
            **self._auth,
        )

    def destroy(self, public_id: str) -> None:
        self._sdk.uploader.destroy(public_id, type="authenticated", resource_type="image", invalidate=True, **self._auth)

    def exists(self, public_id: str) -> bool:
        try:
            self._sdk.api.resource(public_id, type="authenticated", resource_type="image", **self._auth)
            return True
        except self._sdk.exceptions.NotFound:
            return False

    def delivery_url(self, public_id: str, fmt: str) -> str:
        """Signed CDN URL for an authenticated asset (cacheable; does not expire)."""
        url, _ = self._sdk.utils.cloudinary_url(
            public_id, type="authenticated", resource_type="image", format=fmt, sign_url=True, secure=True,
            **self._auth,
        )
        return url

    def download_url(self, public_id: str, fmt: str, expires_at: int) -> str:
        """Signed API download URL that stops working at `expires_at` (for private media)."""
        return self._sdk.utils.private_download_url(
            public_id, fmt, type="authenticated", resource_type="image", expires_at=expires_at, **self._auth
        )

    def fetch(self, url: str) -> bytes | None:
        import httpx

        r = httpx.get(url, timeout=30, follow_redirects=True)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.content

    def list_resources(self, prefix: str) -> Iterator[dict]:
        cursor = None
        while True:
            options = {"type": "authenticated", "resource_type": "image", "prefix": prefix, "max_results": 500}
            if cursor:
                options["next_cursor"] = cursor
            page = self._sdk.api.resources(**options, **self._auth)
            yield from page.get("resources", [])
            cursor = page.get("next_cursor")
            if not cursor:
                return


class CloudinaryStorage(MediaStorage):
    """Cloudinary as a private image store (STORAGE_BACKEND=cloudinary).

    Assets are uploaded with type="authenticated", so Cloudinary never serves them
    without a signature. Key <hex>[_thumb|_orig].<ext> is stored as public id
    <CLOUDINARY_FOLDER>/<first two characters>/<key without extension>; the
    extension is the asset format. `/media/{key}` keeps doing the visibility check
    and then redirects (302) to a signed Cloudinary URL:

    - public (approved + published) images: a signed CDN URL, cacheable for a day;
    - private staff access (signed /media link): a download URL that expires.
    """

    name = "cloudinary"

    def __init__(self, folder: str = "handlooms", client: Any = None, cloud_name: str | None = None,
                 api_key: str | None = None, api_secret: str | None = None) -> None:
        self.client = client if client is not None else CloudinaryClient(cloud_name or "", api_key or "", api_secret or "")
        self.folder = folder.strip("/")

    def public_id(self, key: str) -> str:
        validate_key(key)
        stem = key.rsplit(".", 1)[0]
        return f"{self.folder}/{key[:2]}/{stem}" if self.folder else f"{key[:2]}/{stem}"

    @staticmethod
    def _format(key: str) -> str:
        return key.rsplit(".", 1)[1]

    def _write(self, key: str, data: bytes) -> None:
        self.client.upload(data, self.public_id(key))

    def read_bytes(self, key: str) -> bytes:
        data = self.client.fetch(self.client.delivery_url(self.public_id(key), self._format(key)))
        if data is None:
            raise AppError(404, "not_found", "File not found")
        return data

    def exists(self, key: str) -> bool:
        return self.client.exists(self.public_id(key))

    def _delete(self, key: str) -> None:
        self.client.destroy(self.public_id(key))

    def list_objects(self) -> Iterator[tuple[str, datetime | None]]:
        prefix = f"{self.folder}/" if self.folder else ""
        for res in self.client.list_resources(prefix):
            key = f"{res['public_id'].rsplit('/', 1)[-1]}.{res.get('format', '')}"
            if not KEY_PATTERN.match(key) or self.public_id(key) != res["public_id"]:
                continue
            created = res.get("created_at")
            try:
                when = datetime.fromisoformat(created.replace("Z", "+00:00")) if created else None
            except ValueError:
                when = None
            yield key, when

    def response(self, key: str, headers: dict[str, str], public: bool = False) -> Response:
        public_id, fmt = self.public_id(key), self._format(key)
        out = {k: v for k, v in headers.items() if k.lower() != "cache-control"}
        if public:
            url = self.client.delivery_url(public_id, fmt)
            out["Cache-Control"] = "public, max-age=86400"
        else:
            url = self.client.download_url(public_id, fmt, int(time.time()) + get_settings().media_url_ttl_seconds)
            out["Cache-Control"] = "private, no-store"
        return RedirectResponse(url, status_code=302, headers=out)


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


def cloudinary_credentials(settings: Any) -> tuple[str, str, str] | None:
    """(cloud_name, api_key, api_secret) from CLOUDINARY_URL or the separate settings."""
    from urllib.parse import unquote, urlsplit

    if settings.cloudinary_url:
        parts = urlsplit(settings.cloudinary_url.strip())
        if parts.scheme == "cloudinary" and parts.hostname and parts.username and parts.password:
            return parts.hostname, unquote(parts.username), unquote(parts.password)
        return None
    if settings.cloudinary_cloud_name and settings.cloudinary_api_key and settings.cloudinary_api_secret:
        return settings.cloudinary_cloud_name, settings.cloudinary_api_key, settings.cloudinary_api_secret
    return None


def build_storage() -> MediaStorage:
    settings = get_settings()
    if settings.storage_backend == "cloudinary":
        creds = cloudinary_credentials(settings)
        if creds is None:
            raise RuntimeError("STORAGE_BACKEND=cloudinary needs CLOUDINARY_URL or CLOUDINARY_CLOUD_NAME/API_KEY/API_SECRET")
        cloud, key, secret = creds
        return CloudinaryStorage(settings.cloudinary_folder, cloud_name=cloud, api_key=key, api_secret=secret)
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
