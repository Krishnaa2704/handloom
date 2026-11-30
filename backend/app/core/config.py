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

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_MEDIA_SIGNING_SECRET = "change-me-in-production-please"
DEPLOYED_ENVIRONMENTS = ("staging", "production")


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
    db_statement_timeout_ms: int = 15000
    db_connect_timeout_s: int = 5

    # Comma-separated list of browser origins allowed to call the API directly.
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # --- Firebase Authentication ---
    firebase_project_id: str = "demo-handlooms"
    # When set (e.g. "localhost:9099"), firebase-admin talks to the local emulator.
    firebase_auth_emulator_host: str | None = None
    # Path to a service-account JSON for real Firebase projects (not needed for the emulator).
    firebase_credentials_file: str | None = None
    require_admin_mfa: bool = True

    # --- Demo bootstrap (development only) ---
    seed_demo_users: bool = True
    demo_admin_email: str = "admin@handlooms.local"
    demo_admin_password: str = "Admin@12345"
    demo_worker_email: str = "weaver@handlooms.local"
    demo_worker_password: str = "Worker@12345"

    # --- Media storage ---
    # local: files under MEDIA_ROOT (development, or a persistent volume).
    # gcs: a private Google Cloud Storage bucket; the API still serves /media/{key}.
    storage_backend: Literal["local", "gcs"] = "local"
    media_root: Path = BACKEND_DIR / "uploads"
    gcs_bucket: str | None = None
    # Optional folder inside the bucket, e.g. "media/" (keeps other objects separate).
    gcs_prefix: str = ""
    # Defaults to the project of the runtime service account.
    gcs_project: str | None = None
    max_upload_mb: int = 8
    min_image_px: int = 300
    max_image_px: int = 10000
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
        problems.append("DATABASE_URL is not a valid database URL")
    elif default_db:
        problems.append("DATABASE_URL uses a default password (postgres:postgres); use the Cloud SQL user's own password")
    if not s.require_admin_mfa:
        problems.append("REQUIRE_ADMIN_MFA must be true: admin accounts need two-step verification")
    if s.sql_echo:
        problems.append("SQL_ECHO must be false: it writes query parameters (customer details) to the logs")
    if s.storage_backend == "gcs" and not s.gcs_bucket:
        problems.append("STORAGE_BACKEND=gcs needs GCS_BUCKET")
    return problems


def deployment_warnings(s: Settings) -> list[str]:
    """Settings that work but deserve attention when deployed (logged at start-up)."""
    warnings: list[str] = []
    if s.storage_backend == "local":
        warnings.append(
            "STORAGE_BACKEND=local: uploaded photos are lost when the container is replaced unless "
            "MEDIA_ROOT is a persistent volume (Cloud Run: use STORAGE_BACKEND=gcs)"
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
