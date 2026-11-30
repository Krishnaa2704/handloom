"""docker-entrypoint.sh: config check first, migrations only on request, never seed when deployed."""
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

ENTRYPOINT = Path(__file__).resolve().parents[1] / "docker-entrypoint.sh"
pytestmark = pytest.mark.skipif(shutil.which("sh") is None, reason="needs a POSIX shell")


def run(tmp_path, env, config_exit=0):
    """Run the entrypoint with python/alembic/uvicorn replaced by stubs that log their arguments."""
    log = tmp_path / "calls.log"
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    for name, code in (("python", f'case "$*" in *app.core.config*) exit {config_exit};; esac; exit 0'),
                       ("alembic", "exit 0"), ("uvicorn", "exit 0")):
        stub = bin_dir / name
        stub.write_text(f'#!/bin/sh\necho "{name} $*" >> "{log}"\n{code}\n')
        stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
    full_env = {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", **env}
    result = subprocess.run(["sh", str(ENTRYPOINT)], env=full_env, capture_output=True, text=True, timeout=30)
    calls = log.read_text().splitlines() if log.exists() else []
    return result, calls


def test_development_checks_config_seeds_and_serves(tmp_path):
    result, calls = run(tmp_path, {"ENVIRONMENT": "development"})
    assert result.returncode == 0, result.stderr
    assert calls[0] == "python -m app.core.config"
    assert "python -m app.seed" in calls
    assert not any(c.startswith("alembic") for c in calls)
    assert calls[-1].startswith("uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers")


def test_migrations_run_only_when_requested(tmp_path):
    _, calls = run(tmp_path, {"ENVIRONMENT": "development", "RUN_MIGRATIONS": "1", "SEED_SAMPLE_DATA": "0"})
    assert calls == ["python -m app.core.config", "alembic upgrade head",
                     "uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]


@pytest.mark.parametrize("environment", ["production", "staging"])
def test_never_seeds_when_deployed(tmp_path, environment):
    _, calls = run(tmp_path, {"ENVIRONMENT": environment, "SEED_SAMPLE_DATA": "1", "PORT": "10000"})
    assert "python -m app.seed" not in calls
    assert calls[-1].startswith("uvicorn app.main:app --host 0.0.0.0 --port 10000")


def test_unsafe_configuration_stops_start_up(tmp_path):
    result, calls = run(tmp_path, {"ENVIRONMENT": "production", "RUN_MIGRATIONS": "1"}, config_exit=1)
    assert result.returncode != 0
    assert calls == ["python -m app.core.config"]
