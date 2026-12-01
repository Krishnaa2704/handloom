"""Managed Postgres (Neon) URLs and pool settings; Firebase service account from an env var."""
import base64
import json
import logging

import pytest

from app.core import firebase
from app.core.config import Settings, deployment_problems, normalize_database_url
from app.database import connect_args, engine_options

FAKE_SA = {
    "type": "service_account",
    "project_id": "pilot-project",
    "private_key_id": "0000",
    "private_key": "-----BEGIN PRIVATE KEY-----\nnot-a-real-key\n-----END PRIVATE KEY-----\n",
    "client_email": "api@pilot-project.iam.gserviceaccount.com",
}


@pytest.mark.parametrize("raw,expected", [
    ("postgres://u:p@ep-x.neon.tech/db?sslmode=require", "postgresql+psycopg2://u:p@ep-x.neon.tech/db?sslmode=require"),
    ("postgresql://u:p@host:5432/db", "postgresql+psycopg2://u:p@host:5432/db"),
    ("postgresql+psycopg2://u:p@host/db", "postgresql+psycopg2://u:p@host/db"),
    ("  postgres://u:p@host/db  ", "postgresql+psycopg2://u:p@host/db"),
    ("sqlite:///x.db", "sqlite:///x.db"),
])
def test_database_url_normalised(raw, expected):
    assert normalize_database_url(raw) == expected
    assert Settings(database_url=raw).database_url == expected


def test_sslmode_reaches_the_driver():
    from sqlalchemy.engine import make_url

    s = Settings(database_url="postgres://u:p@ep-x-pooler.neon.tech/db?sslmode=require&channel_binding=require")
    url = make_url(s.database_url)
    assert url.drivername == "postgresql+psycopg2" and url.query["sslmode"] == "require"


def test_pool_and_statement_timeout_settings():
    s = Settings(db_pool_size=3, db_max_overflow=2, db_pool_recycle=120, db_statement_timeout_ms=0)
    opts = engine_options(s)
    assert (opts["pool_size"], opts["max_overflow"], opts["pool_recycle"]) == (3, 2, 120)
    assert opts["pool_pre_ping"] is True
    assert "options" not in connect_args(s)  # pooled endpoints reject startup options
    defaults = Settings()
    assert (defaults.db_pool_size, defaults.db_max_overflow, defaults.db_pool_recycle) == (5, 5, 300)
    assert connect_args(defaults)["options"] == "-c statement_timeout=15000"


def test_service_account_raw_and_base64():
    raw = json.dumps(FAKE_SA)
    assert firebase.parse_service_account(raw)["project_id"] == "pilot-project"
    b64 = base64.b64encode(raw.encode()).decode()
    assert firebase.parse_service_account(b64)["client_email"] == FAKE_SA["client_email"]


@pytest.mark.parametrize("value,message", [
    ("{not json", "neither JSON"),
    ("%%%not-base64%%%", "neither JSON"),
    (json.dumps({"type": "authorized_user"}), "service-account key"),
    (json.dumps({**FAKE_SA, "private_key": ""}), "missing private_key"),
])
def test_service_account_errors_never_echo_the_value(value, message):
    with pytest.raises(ValueError) as err:
        firebase.parse_service_account(value)
    assert message in str(err.value) and "not-a-real-key" not in str(err.value) and value not in str(err.value)


def test_firebase_credential_prefers_env_json(monkeypatch, caplog):
    seen = []
    monkeypatch.setattr(firebase.credentials, "Certificate", lambda arg: seen.append(arg) or "cert")
    caplog.set_level(logging.DEBUG)
    s = Settings(firebase_auth_emulator_host=None, firebase_service_account_json=base64.b64encode(json.dumps(FAKE_SA).encode()).decode(),
                 firebase_credentials_file="/ignored.json")
    assert firebase.service_account_credential(s) == "cert" and seen == [FAKE_SA]
    seen.clear()
    assert firebase.service_account_credential(Settings(firebase_auth_emulator_host=None, firebase_credentials_file="/sa.json")) == "cert"
    assert seen == ["/sa.json"]
    assert firebase.service_account_credential(Settings(firebase_auth_emulator_host="localhost:9099",
                                                        firebase_service_account_json=json.dumps(FAKE_SA))) is None
    with pytest.raises(RuntimeError) as err:
        firebase.service_account_credential(Settings(firebase_auth_emulator_host=None, firebase_service_account_json="{bad"))
    assert "{bad" not in str(err.value)
    assert "not-a-real-key" not in caplog.text
    assert "not-a-real-key" not in repr(s)


def test_deployment_check_flags_unusable_service_account_json():
    s = Settings(firebase_service_account_json="{bad")
    assert any(p.startswith("FIREBASE_SERVICE_ACCOUNT_JSON") for p in deployment_problems(s))
    ok = Settings(firebase_service_account_json=json.dumps(FAKE_SA))
    assert not any(p.startswith("FIREBASE_SERVICE_ACCOUNT_JSON") for p in deployment_problems(ok))


def test_backup_and_restore_scripts(tmp_path):
    """backup-db.sh writes a custom-format dump; restore-db.sh needs an empty target or --force."""
    import os
    import shutil
    import subprocess

    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url

    if not all(shutil.which(t) for t in ("pg_dump", "pg_restore", "psql")):
        pytest.skip("PostgreSQL client tools not installed")
    scripts = os.path.join(os.path.dirname(__file__), "..", "..", "scripts")
    src = os.environ["DATABASE_URL"]
    target = make_url(src).set(database=make_url(src).database + "_restore")
    admin = create_engine(make_url(src).set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{target.database}"'))
        conn.execute(text(f'CREATE DATABASE "{target.database}"'))
    target_url = target.render_as_string(hide_password=False)
    try:
        r = subprocess.run([f"{scripts}/backup-db.sh", str(tmp_path)], env={**os.environ, "DATABASE_URL": src},
                           capture_output=True, text=True, timeout=120)
        assert r.returncode == 0, r.stderr
        dump = next(tmp_path.glob("handlooms-*.dump"))
        env = {**os.environ, "DATABASE_URL": target_url}
        run = lambda *a: subprocess.run([f"{scripts}/restore-db.sh", str(dump), *a], env=env,  # noqa: E731
                                        capture_output=True, text=True, timeout=120)
        assert run().returncode == 0
        refused = run()
        assert refused.returncode == 1 and "Refusing" in refused.stderr
        assert run("--force").returncode == 0
        versions = []
        for url in (src, target_url):
            eng = create_engine(url)
            with eng.connect() as conn:
                versions.append(conn.execute(text("SELECT version_num FROM alembic_version")).scalar())
            eng.dispose()
        assert versions[0] == versions[1] is not None
    finally:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{target.database}" WITH (FORCE)'))
        admin.dispose()


def test_database_url_pasted_with_quotes_is_accepted():
    from app.core.config import normalize_database_url

    raw = "postgresql://u:pw@ep-x.aws.neon.tech/neondb?sslmode=require"
    for pasted in (f"'{raw}'", f'"{raw}"', f"  '{raw}'\n"):
        assert normalize_database_url(pasted) == "postgresql+psycopg2://u:pw@ep-x.aws.neon.tech/neondb?sslmode=require"


def test_firebase_project_id_must_match_service_account():
    import json

    from app.core.config import Settings, deployment_problems

    key = json.dumps({"type": "service_account", "project_id": "handloom-fdd19", "private_key": "-----BEGIN PRIVATE KEY-----\nx\n-----END PRIVATE KEY-----\n", "client_email": "a@handloom-fdd19.iam.gserviceaccount.com"})
    base = dict(_env_file=None, environment="production", firebase_service_account_json=key)
    wrong = deployment_problems(Settings(**base, firebase_project_id="handloom"))
    assert any("does not match the service account" in p for p in wrong)
    right = deployment_problems(Settings(**base, firebase_project_id="handloom-fdd19"))
    assert not any("does not match the service account" in p for p in right)
