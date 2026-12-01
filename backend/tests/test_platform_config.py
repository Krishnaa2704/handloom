"""Production safety rails: deployed environments refuse development settings."""
import pytest
from pydantic import ValidationError

from app.core.config import (
    Settings,
    UnsafeConfigurationError,
    check_settings,
    deployment_problems,
    deployment_warnings,
)

SAFE = dict(
    environment="production",
    database_url="postgresql+psycopg2://handlooms_app:Zq8vR2mLx9TbW4nK@/handlooms?host=/cloudsql/p:asia-south1:db",
    cors_origins="https://www.handlooms.example",
    firebase_project_id="handlooms-prod",
    firebase_auth_emulator_host=None,
    require_admin_mfa=True,
    seed_demo_users=False,
    media_signing_secret="Vb7Qx2Lm9Rt4Kp8Wz1Nc6Hs3Jd5Fg0Ya_TuIoPe",
    ai_provider="disabled",
    storage_backend="gcs",
    gcs_bucket="handlooms-media-prod",
    trusted_proxy_hops=2,
)


def make(**overrides) -> Settings:
    return Settings(_env_file=None, **{**SAFE, **overrides})


def test_safe_production_config_passes():
    s = make()
    assert deployment_problems(s) == []
    check_settings(s)  # does not raise


@pytest.mark.parametrize(
    "overrides, fragment",
    [
        ({"media_signing_secret": "change-me-in-production-please"}, "MEDIA_SIGNING_SECRET"),
        ({"media_signing_secret": "short-but-sixteen!"}, "MEDIA_SIGNING_SECRET"),
        ({"media_signing_secret": "replace-with-a-long-random-string-xxxxxxxxxx"}, "MEDIA_SIGNING_SECRET"),
        ({"firebase_auth_emulator_host": "localhost:9099"}, "FIREBASE_AUTH_EMULATOR_HOST"),
        ({"firebase_project_id": "demo-handlooms"}, "FIREBASE_PROJECT_ID"),
        ({"ai_provider": "mock"}, "AI_PROVIDER=mock"),
        ({"ai_provider": "http"}, "AI_PROVIDER_URL"),
        ({"seed_demo_users": True}, "SEED_DEMO_USERS"),
        ({"cors_origins": "*"}, "CORS_ORIGINS"),
        ({"cors_origins": "https://www.handlooms.example,http://localhost:3000"}, "http://localhost:3000"),
        ({"cors_origins": "https://127.0.0.1"}, "CORS_ORIGINS"),
        ({"cors_origins": "http://www.handlooms.example"}, "CORS_ORIGINS"),
        ({"database_url": "postgresql+psycopg2://postgres:postgres@localhost:5432/handlooms"}, "DATABASE_URL"),
        ({"database_url": "not a url"}, "DATABASE_URL"),
        ({"require_admin_mfa": False}, "REQUIRE_ADMIN_MFA"),
        ({"sql_echo": True}, "SQL_ECHO"),
        ({"gcs_bucket": None}, "GCS_BUCKET"),
    ],
)
def test_each_unsafe_setting_is_reported(overrides, fragment):
    problems = deployment_problems(make(**overrides))
    assert len(problems) == 1 and fragment in problems[0], problems


def test_startup_error_lists_every_problem():
    s = make(seed_demo_users=True, ai_provider="mock", firebase_auth_emulator_host="localhost:9099",
             require_admin_mfa=False, cors_origins="*", media_signing_secret="change-me-in-production-please",
             database_url="postgresql+psycopg2://postgres:postgres@localhost:5432/handlooms")
    with pytest.raises(UnsafeConfigurationError) as err:
        check_settings(s)
    message = str(err.value)
    for name in ("SEED_DEMO_USERS", "AI_PROVIDER", "FIREBASE_AUTH_EMULATOR_HOST", "REQUIRE_ADMIN_MFA",
                 "CORS_ORIGINS", "MEDIA_SIGNING_SECRET", "DATABASE_URL"):
        assert name in message


def test_staging_is_held_to_the_same_rules():
    with pytest.raises(UnsafeConfigurationError):
        check_settings(make(environment="staging", ai_provider="mock"))


def test_development_defaults_are_allowed_outside_deployed_environments():
    for env in ("development", "test"):
        check_settings(Settings(_env_file=None, environment=env))


def test_unknown_environment_name_is_rejected():
    # "prod" must not silently run with development behaviour.
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="prod")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ai_provider="magic")


def test_cli_exit_code(monkeypatch, capsys):
    from app.core import config

    monkeypatch.setattr(config, "get_settings", lambda: make(seed_demo_users=True))
    assert config._cli() == 1
    assert "SEED_DEMO_USERS" in capsys.readouterr().err
    monkeypatch.setattr(config, "get_settings", lambda: make())
    assert config._cli() == 0


def test_deployment_warnings():
    assert deployment_warnings(make()) == [w for w in deployment_warnings(make()) if "RATE_LIMIT_BACKEND" in w]
    warnings = " ".join(deployment_warnings(make(storage_backend="local", trusted_proxy_hops=None)))
    assert "STORAGE_BACKEND=local" in warnings and "TRUSTED_PROXY_HOPS" in warnings


def test_demo_users_are_never_bootstrapped_when_deployed(monkeypatch, db):
    from app.services import users

    calls = []

    class Spy:
        def __getattr__(self, name):
            calls.append(name)
            raise AssertionError(f"Firebase called: {name}")

    monkeypatch.setattr(users, "accounts", Spy())
    for env in ("staging", "production"):
        monkeypatch.setattr(users, "get_settings", lambda env=env: make(
            environment=env, seed_demo_users=True, firebase_auth_emulator_host="localhost:9099"))
        users.bootstrap_demo_users(db)
    assert calls == []


def test_seed_script_refuses_production(monkeypatch):
    from app import seed

    monkeypatch.setattr(seed, "get_settings", lambda: make())
    monkeypatch.setattr("sys.argv", ["seed"])
    with pytest.raises(SystemExit, match="production"):
        seed.main()


def test_ai_disabled_refuses_new_jobs(client, world, monkeypatch):
    from app.ai import jobs
    from app.core.config import get_settings
    from tests.conftest import ADMIN

    monkeypatch.setattr(jobs, "get_settings", lambda: get_settings().model_copy(update={"ai_provider": "disabled"}))
    r = client.post("/admin/ai/generate", headers=ADMIN, json={"product_id": 1, "source_image_id": 1})
    assert r.status_code == 503 and r.json()["error"]["code"] == "ai_disabled"


def test_admin_mfa_off_needs_explicit_pilot_waiver():
    """Production refuses admin login without two-step verification unless the risk is explicitly accepted."""
    from app.core.config import ADMIN_MFA_WAIVER_VALUE

    refused = deployment_problems(make(require_admin_mfa=False))
    assert any("REQUIRE_ADMIN_MFA" in p for p in refused)
    assert any("REQUIRE_ADMIN_MFA" in p for p in deployment_problems(make(require_admin_mfa=False, admin_mfa_waiver="yes")))

    waived = make(require_admin_mfa=False, admin_mfa_waiver=ADMIN_MFA_WAIVER_VALUE)
    assert not any("REQUIRE_ADMIN_MFA" in p for p in deployment_problems(waived))
    assert any("two-step verification is OFF" in w for w in deployment_warnings(waived))
    assert not any("two-step" in w for w in deployment_warnings(make()))
