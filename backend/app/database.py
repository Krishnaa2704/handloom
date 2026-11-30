"""Database engine, session factory and FastAPI dependency.

Works with local PostgreSQL and managed providers such as Neon: postgres:// URLs
are normalised to the psycopg2 driver (see config.normalize_database_url), query
parameters like `sslmode=require` pass straight through to libpq, and the pool is
small and recycled (DB_POOL_SIZE, DB_MAX_OVERFLOW, DB_POOL_RECYCLE). Pooled
endpoints reject the `options=-c statement_timeout=...` startup parameter, so set
DB_STATEMENT_TIMEOUT_MS=0 when using one.
"""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .core.config import Settings, get_settings

settings = get_settings()


def connect_args(s: Settings) -> dict:
    if not s.database_url.startswith("postgresql"):
        return {}
    args: dict = {"connect_timeout": s.db_connect_timeout_s}
    if s.db_statement_timeout_ms > 0:
        args["options"] = f"-c statement_timeout={s.db_statement_timeout_ms}"
    return args


def engine_options(s: Settings) -> dict:
    return {
        "echo": s.sql_echo,
        "pool_pre_ping": True,
        "pool_timeout": 10,
        "pool_size": s.db_pool_size,
        "max_overflow": s.db_max_overflow,
        "pool_recycle": s.db_pool_recycle,
        "connect_args": connect_args(s),
        # Deployed: keep bound values (customer details) out of error messages and logs.
        "hide_parameters": s.is_deployed,
        "future": True,
    }


engine = create_engine(settings.database_url, **engine_options(settings))

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
