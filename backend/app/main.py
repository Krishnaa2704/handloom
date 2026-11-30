"""Handlooms API entry point: `python -m uvicorn app.main:app --reload`."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .ai.jobs import recover_and_resume
from .core.config import get_settings
from .core.errors import register_error_handlers
from .database import SessionLocal, engine
from .routers import account as account_router
from .routers import admin_customers as admin_customers_router
from .routers import admin, admin_site, auth, inventory, public, site, worker
from .services.users import bootstrap_demo_users

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("handlooms")
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Schema is managed by Alembic (`alembic upgrade head`), not create_all().
    if settings.environment != "test":
        try:
            with SessionLocal() as db:
                bootstrap_demo_users(db)
        except Exception as exc:
            logger.warning("Demo user bootstrap skipped: %s", exc)
        recover_and_resume()
    yield


app = FastAPI(
    title=settings.app_name,
    version="2.0.0",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    return response


register_error_handlers(app)


@app.get("/", tags=["Health"])
def root():
    return {"message": "Handlooms backend is running", "docs": "/docs"}


@app.get("/health", tags=["Health"])
def health():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    return {
        "status": "healthy" if db_ok else "degraded",
        "database": "connected" if db_ok else "unreachable",
        "auth": "firebase-emulator" if settings.firebase_auth_emulator_host else "firebase",
        "ai_provider": settings.ai_provider,
    }


app.include_router(public.router)
app.include_router(auth.router)
app.include_router(worker.router)
app.include_router(admin.router)
app.include_router(account_router.router)
app.include_router(admin_customers_router.router)
app.include_router(site.router)
app.include_router(admin_site.router)
app.include_router(inventory.admin_router)
app.include_router(inventory.worker_router)
