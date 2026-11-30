"""Database engine, session factory and FastAPI dependency."""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .core.config import get_settings

settings = get_settings()

def _connect_args() -> dict:
    if not settings.database_url.startswith("postgresql"):
        return {}
    args: dict = {"connect_timeout": settings.db_connect_timeout_s}
    if settings.db_statement_timeout_ms > 0:
        args["options"] = f"-c statement_timeout={settings.db_statement_timeout_ms}"
    return args


engine = create_engine(
    settings.database_url,
    echo=settings.sql_echo,
    pool_pre_ping=True,
    pool_timeout=10,
    connect_args=_connect_args(),
    # Deployed: keep bound values (customer details) out of error messages and logs.
    hide_parameters=settings.is_deployed,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
