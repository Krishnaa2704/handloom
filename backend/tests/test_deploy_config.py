"""Deployment files at the repository root: Render blueprint and GitHub workflows."""
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")  # installed with uvicorn[standard]

ROOT = Path(__file__).resolve().parents[2]
SECRETS = {"DATABASE_URL", "MEDIA_SIGNING_SECRET", "CLOUDINARY_URL", "FIREBASE_SERVICE_ACCOUNT_JSON",
           "FIREBASE_PROJECT_ID", "CORS_ORIGINS"}


def _render_service():
    services = yaml.safe_load((ROOT / "render.yaml").read_text())["services"]
    return next(s for s in services if s["name"] == "handlooms-api")


def test_render_blueprint_keeps_secrets_out_of_the_repository():
    env = {e["key"]: e for e in _render_service()["envVars"]}
    for key in SECRETS:
        assert env[key] == {"key": key, "sync": False}, key
    assert env["ENVIRONMENT"]["value"] == "production"
    assert env["AI_PROVIDER"]["value"] == "disabled"
    assert env["SEED_DEMO_USERS"]["value"] == "false"


def test_render_blueprint_checks_config_and_migrates_before_serving():
    service = _render_service()
    assert service["plan"] == "free" and service["rootDir"] == "backend"
    assert service["healthCheckPath"] == "/health"
    steps = [s.strip() for s in service["startCommand"].split("&&")]
    assert steps[0] == "python -m app.core.config"
    assert steps[1] == "alembic upgrade head"
    assert steps[2].startswith("uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers")


def test_workflows_are_valid_and_keep_warm_is_opt_in():
    workflows = ROOT / ".github" / "workflows"
    ci = yaml.safe_load((workflows / "ci.yml").read_text())
    assert {"backend", "frontend"} <= set(ci["jobs"])
    warm = yaml.safe_load((workflows / "keep-warm.yml").read_text())
    assert warm["jobs"]["ping"]["if"].strip() == "${{ vars.KEEP_WARM_URL != '' }}"
    # PyYAML reads the `on:` key as True.
    assert warm[True]["schedule"][0]["cron"] == "*/10 * * * *"
