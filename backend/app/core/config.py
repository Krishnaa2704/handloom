"""Application settings, read from environment variables (and backend/.env)."""
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Handlooms API"
    environment: str = "development"  # development | test | production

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
    media_root: Path = BACKEND_DIR / "uploads"
    max_upload_mb: int = 8
    min_image_px: int = 300
    max_image_px: int = 10000
    media_signing_secret: str = Field(default="change-me-in-production-please", min_length=16)
    media_url_ttl_seconds: int = 3600

    # --- AI assistance ---
    ai_provider: str = "mock"  # mock | http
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

    # --- Rate limiting (per client IP, in-process) ---
    rate_limit_enquiries_per_hour: int = 10

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
