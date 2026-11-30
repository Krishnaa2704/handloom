"""Readiness: can this instance serve traffic? (database reachable, schema at the latest migration).

`/health` stays a cheap liveness check; `/ready` is what a load balancer, Cloud Run
startup probe or deploy script should wait for after a release migration.
"""
from functools import lru_cache

from sqlalchemy import text
from sqlalchemy.engine import Engine

from .config import BACKEND_DIR


@lru_cache(maxsize=1)
def expected_heads() -> frozenset[str]:
    """Head revision(s) of the migration scripts shipped with this build."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    return frozenset(ScriptDirectory.from_config(cfg).get_heads())


def _engine() -> Engine:
    from ..database import engine

    return engine


def check_readiness() -> tuple[bool, dict]:
    report: dict = {"status": "not_ready", "database": "unreachable", "migrations": "unknown"}
    try:
        with _engine().connect() as conn:
            conn.execute(text("SELECT 1"))
            report["database"] = "ok"
            if conn.execute(text("SELECT to_regclass('alembic_version')")).scalar() is None:
                current: set[str] = set()
            else:
                current = set(conn.execute(text("SELECT version_num FROM alembic_version")).scalars())
    except Exception:
        return False, report
    report["revision"] = sorted(current)
    try:
        heads = expected_heads()
    except Exception:
        return False, report
    if current == heads:
        report.update(status="ready", migrations="current")
        return True, report
    report.update(migrations="pending", expected=sorted(heads))
    return False, report
