"""Application settings, read from environment variables (and backend/.env).

Deployed environments (staging, production) refuse to start with development
values: see `deployment_problems()` at the bottom of this file and
docs/DEPLOYMENT_GUIDE.md. Check a configuration without starting the API:

    python -m app.core.config
"""
import sys
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_MEDIA_SIGNING_SECRET = "change-me-in-production-please"
DEPLOYED_ENVIRONMENTS = ("staging", "production")


ADMIN_MFA_WAIVER_VALUE = "pilot-accepts-risk"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Handlooms API"
    # Unknown values (e.g. "prod") fail at start-up instead of silently running as development.
    environment: Literal["development", "test", "staging", "production"] = "development"
    # "auto" logs JSON lines in staging/production (Cloud Logging) and plain text elsewhere.
    log_format: Literal["auto", "json", "plain"] = "auto"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/handlooms"
    sql_echo: bool = False
    # Server-side limits so a slow query or unreachable database fails fast
    # instead of holding a request open. 0 disables the statement timeout.
    # Pooled endpoints (Neon "-pooler", PgBouncer) reject the startup option used
    # for this: set DB_STATEMENT_TIMEOUT_MS=0 there.
    db_statement_timeout_ms: int = 15000
    db_connect_timeout_s: int = 5
    # Connection pool per API process. Free managed databases allow few connections.
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)
    # Recycle connections before managed databases or proxies drop idle ones.
    db_pool_recycle: int = Field(default=300, ge=-1)

    # Comma-separated list of browser origins allowed to call the API directly.
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # --- Firebase Authentication ---
    firebase_project_id: str = "demo-handlooms"
    # When set (e.g. "localhost:9099"), firebase-admin talks to the local emulator.
    firebase_auth_emulator_host: str | None = None
    # Path to a service-account JSON for real Firebase projects (not needed for the emulator).
    firebase_credentials_file: str | None = None
    # Or the service-account JSON itself (raw JSON or base64), e.g. a secret env var on a host
    # without files. Takes precedence over the file. Never logged.
    firebase_service_account_json: str | None = Field(default=None, repr=False)
    require_admin_mfa: bool = True
    # Admins sign in with an authenticator-app code (TOTP, free on Firebase's Spark plan).
    # Deployed environments refuse REQUIRE_ADMIN_MFA=false unless the owner explicitly accepts the
    # risk by setting ADMIN_MFA_WAIVER to exactly ADMIN_MFA_WAIVER_VALUE (emergency only; not needed
    # with authenticator apps). Logged as a warning on every start.
    admin_mfa_waiver: str | None = None

    # --- Demo bootstrap (development only) ---
    seed_demo_users: bool = True
    demo_admin_email: str = "admin@handlooms.local"
    demo_admin_password: str = "Admin@12345"
    demo_worker_email: str = "weaver@handlooms.local"
    demo_worker_password: str = "Worker@12345"

    # --- Media storage ---
    # local: files under MEDIA_ROOT (development, or a persistent volume).
    # gcs: a private Google Cloud Storage bucket; the API still serves /media/{key}.
    # cloudinary: authenticated (private) Cloudinary assets; /media redirects to signed URLs.
    storage_backend: Literal["local", "gcs", "cloudinary"] = "local"
    media_root: Path = BACKEND_DIR / "uploads"
    gcs_bucket: str | None = None
    # Optional folder inside the bucket, e.g. "media/" (keeps other objects separate).
    gcs_prefix: str = ""
    # Defaults to the project of the runtime service account.
    gcs_project: str | None = None
    # cloudinary://<api_key>:<api_secret>@<cloud_name>, or the three values below.
    cloudinary_url: str | None = Field(default=None, repr=False)
    cloudinary_cloud_name: str | None = None
    cloudinary_api_key: str | None = None
    cloudinary_api_secret: str | None = Field(default=None, repr=False)
    cloudinary_folder: str = "handlooms"
    max_upload_mb: int = 8
    # Accepted upload dimensions (shortest side >= min, longest side <= max).
    min_image_px: int = 300
    max_image_px: int = 10000
    # Stored output: WebP, long edge at most IMAGE_MAX_PX / THUMB_MAX_PX.
    image_max_px: int = Field(default=1600, ge=320, le=6000)
    image_quality: int = Field(default=82, ge=40, le=100)
    thumb_max_px: int = Field(default=480, ge=120, le=1600)
    thumb_quality: int = Field(default=78, ge=40, le=100)
    image_webp_method: int = Field(default=4, ge=0, le=6)
    # Keep a private, metadata-free full-resolution JPEG of each product photo.
    keep_originals: bool = False
    media_signing_secret: str = Field(default=DEFAULT_MEDIA_SIGNING_SECRET, min_length=16)
    media_url_ttl_seconds: int = 3600

    # --- AI assistance ---
    # mock: offline placeholder (development); http: real provider; disabled: previews off.
    ai_provider: Literal["mock", "http", "disabled"] = "mock"
    ai_provider_url: str | None = None
    ai_provider_api_key: str | None = None
    ai_daily_limit_per_user: int = 25
    ai_max_attempts: int = 3

    # --- Public site ---
    # Defaults for the business settings row, used once on first read; after
    # that admins edit them in the console (Settings).
    store_name: str = "Handlooms"
    store_hours: str | None = None
    whatsapp_number: str = "919000000000"
    store_email: str = "hello@handlooms.local"
    store_phone: str = "+91 90000 00000"
    store_address: str = "Showroom visits by appointment"

    # --- Inventory ---
    # How sold-out products appear in public listings: show | demote | hide.
    sold_out_policy: str = "show"

    # --- Rate limiting (per client IP) ---
    rate_limit_enquiries_per_hour: int = 10
    # "memory" counts per process; see app/core/ratelimit.py to plug in a shared store.
    rate_limit_backend: Literal["memory"] = "memory"
    # How many proxies in front of the API append to X-Forwarded-For. The client is
    # the entry that many places from the right (Cloud Run web -> Cloud Run API: 2).
    # 0 ignores the header. Unset keeps the old behaviour (first entry, spoofable).
    trusted_proxy_hops: int | None = Field(default=None, ge=0, le=10)

    @field_validator("database_url")
    @classmethod
    def _normalise_database_url(cls, v: str) -> str:
        return normalize_database_url(v)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def is_deployed(self) -> bool:
        """Staging and production: real users or real data, so no development shortcuts."""
        return self.environment in DEPLOYED_ENVIRONMENTS

    @property
    def json_logs(self) -> bool:
        return self.log_format == "json" or (self.log_format == "auto" and self.is_deployed)


def normalize_database_url(url: str) -> str:
    """Managed providers (Neon, Render, Heroku) hand out postgres:// or postgresql://
    URLs; SQLAlchemy needs an explicit driver. Query parameters such as
    sslmode=require are kept and passed through to psycopg2."""
    url = url.strip()
    # Copying from a provider's "psql" snippet or a shell example often brings the quotes along.
    if len(url) >= 2 and url[0] == url[-1] and url[0] in "'\"":
        url = url[1:-1].strip()
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg2://" + url[len(prefix):]
    return url


@lru_cache
def get_settings() -> Settings:
    return Settings()


# ---------- start-up safety checks ----------
MIN_SECRET_LENGTH = 32
_PLACEHOLDER_MARKERS = ("change-me", "changeme", "replace-with", "replace-me", "dev-secret", "example", "secret-here")
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1", "[::1]"}
_DEFAULT_DB_PASSWORDS = {"postgres", "password", "changeme"}


class UnsafeConfigurationError(RuntimeError):
    """Raised at start-up when a deployed environment has development settings."""


def _origin_problem(origin: str) -> bool:
    if "*" in origin:
        return True
    parts = urlsplit(origin)
    host = (parts.hostname or "").lower()
    return parts.scheme != "https" or not host or host in _LOCAL_HOSTS or host.endswith((".localhost", ".local"))


def _db_uses_default_credentials(url: str) -> bool | None:
    """True for postgres:postgres-style credentials, None if the URL can't be parsed."""
    from sqlalchemy.engine import make_url  # local import keeps settings import-light

    try:
        parsed = make_url(url)
    except Exception:
        return None
    password = (parsed.password or "").lower()
    return password in _DEFAULT_DB_PASSWORDS


def deployment_problems(s: Settings) -> list[str]:
    """Every reason this configuration must not serve real users (empty list = safe)."""
    problems: list[str] = []
    secret = s.media_signing_secret
    if (
        secret == DEFAULT_MEDIA_SIGNING_SECRET
        or len(secret) < MIN_SECRET_LENGTH
        or any(m in secret.lower() for m in _PLACEHOLDER_MARKERS)
    ):
        problems.append(
            f"MEDIA_SIGNING_SECRET must be a random value of at least {MIN_SECRET_LENGTH} characters, not a "
            "placeholder (generate one: python -c \"import secrets; print(secrets.token_urlsafe(48))\")"
        )
    if s.firebase_auth_emulator_host:
        problems.append("FIREBASE_AUTH_EMULATOR_HOST must be unset: the emulator accepts unsigned tokens")
    if s.firebase_project_id.startswith("demo-"):
        problems.append("FIREBASE_PROJECT_ID must be the real Firebase project ID (demo-* IDs only work with the emulator)")
    if s.ai_provider == "mock":
        problems.append("AI_PROVIDER=mock is for development; set AI_PROVIDER=disabled or configure a real provider")
    if s.ai_provider == "http" and not (s.ai_provider_url and s.ai_provider_api_key):
        problems.append("AI_PROVIDER=http needs AI_PROVIDER_URL and AI_PROVIDER_API_KEY")
    if s.seed_demo_users:
        problems.append("SEED_DEMO_USERS must be false: demo staff logins are for development only")
    bad_origins = [o for o in s.cors_origin_list if _origin_problem(o)]
    if bad_origins:
        problems.append(
            "CORS_ORIGINS may only list exact https:// origins of the live site (no *, localhost or http://): "
            + ", ".join(bad_origins)
        )
    default_db = _db_uses_default_credentials(s.database_url)
    if default_db is None:
        problems.append(
            "DATABASE_URL is not a valid database URL: paste only the connection string, starting with "
            "postgresql:// (no 'psql' in front, no quotes or spaces around it)"
        )
    elif default_db:
        problems.append("DATABASE_URL uses a default password (postgres:postgres); use the Cloud SQL user's own password")
    if not s.require_admin_mfa and s.admin_mfa_waiver != ADMIN_MFA_WAIVER_VALUE:
        problems.append(
            "REQUIRE_ADMIN_MFA must be true: admin accounts need two-step verification "
            "with an authenticator app; enable it once with `python -m app.auth_setup enable-totp` "
            f"(emergency only: ADMIN_MFA_WAIVER={ADMIN_MFA_WAIVER_VALUE} accepts the risk)"
        )
    if s.sql_echo:
        problems.append("SQL_ECHO must be false: it writes query parameters (customer details) to the logs")
    if s.storage_backend == "gcs" and not s.gcs_bucket:
        problems.append("STORAGE_BACKEND=gcs needs GCS_BUCKET")
    if s.storage_backend == "cloudinary":
        from .storage import cloudinary_credentials  # local import: storage imports this module

        if cloudinary_credentials(s) is None:
            problems.append(
                "STORAGE_BACKEND=cloudinary needs CLOUDINARY_URL (cloudinary://key:secret@cloud) or "
                "CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY and CLOUDINARY_API_SECRET"
            )
    if s.firebase_service_account_json:
        from .firebase import parse_service_account

        try:
            account = parse_service_account(s.firebase_service_account_json)
        except ValueError as exc:
            problems.append(f"FIREBASE_SERVICE_ACCOUNT_JSON: {exc}")
        else:
            # Found on the first live sign-in: a project ID that doesn't match the key makes every
            # staff token fail verification (endless 401 at sign-in) instead of failing at start-up.
            key_project = account.get("project_id")
            if key_project and key_project != (s.firebase_project_id or "").strip():
                problems.append(
                    f"FIREBASE_PROJECT_ID ({s.firebase_project_id!r}) does not match the service account's "
                    f"project_id ({key_project!r}); every sign-in would be rejected"
                )
    return problems


def deployment_warnings(s: Settings) -> list[str]:
    """Settings that work but deserve attention when deployed (logged at start-up)."""
    warnings: list[str] = []
    if not s.require_admin_mfa:
        warnings.append(
            "Admin two-step verification is OFF (ADMIN_MFA_WAIVER): a leaked admin password gives full access. "
            "Set REQUIRE_ADMIN_MFA=true; admins use an authenticator app (docs/AUTHENTICATION.md)."
        )
    if s.storage_backend == "local":
        warnings.append(
            "STORAGE_BACKEND=local: uploaded photos are lost when the container is replaced unless "
            "MEDIA_ROOT is a persistent volume (use STORAGE_BACKEND=cloudinary or gcs)"
        )
    if s.trusted_proxy_hops is None:
        warnings.append(
            "TRUSTED_PROXY_HOPS is unset: rate limits trust the first X-Forwarded-For entry, which clients can forge "
            "(Cloud Run web -> API: set 2)"
        )
    if s.rate_limit_backend == "memory":
        warnings.append("RATE_LIMIT_BACKEND=memory counts per process: with several instances each one allows the full limit")
    return warnings


def check_settings(s: Settings) -> None:
    """Raise UnsafeConfigurationError listing every problem; no-op outside staging/production."""
    if not s.is_deployed:
        return
    problems = deployment_problems(s)
    if problems:
        lines = "\n".join(f"  - {p}" for p in problems)
        raise UnsafeConfigurationError(
            f"Refusing to start with ENVIRONMENT={s.environment}. Fix these settings:\n{lines}"
        )


def _cli() -> int:
    s = get_settings()
    try:
        check_settings(s)
    except UnsafeConfigurationError as exc:
        print(exc, file=sys.stderr)
        return 1
    for warning in deployment_warnings(s) if s.is_deployed else []:
        print(f"warning: {warning}", file=sys.stderr)
    print(f"Configuration OK for ENVIRONMENT={s.environment}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
