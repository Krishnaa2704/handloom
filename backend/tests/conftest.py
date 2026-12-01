"""Test setup: a separate database, temporary media folder and a fake token verifier.

Run from backend/:  python -m pytest
Needs PostgreSQL with a `handlooms_test` database (see README).
"""
import io
import os
import tempfile

TEST_DB = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/handlooms_test"
)
os.environ["DATABASE_URL"] = TEST_DB
os.environ["ENVIRONMENT"] = "test"
os.environ["MEDIA_ROOT"] = tempfile.mkdtemp(prefix="handlooms-test-media-")
os.environ["FIREBASE_AUTH_EMULATOR_HOST"] = ""
os.environ["SEED_DEMO_USERS"] = "false"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.firebase import InvalidToken, VerifiedToken  # noqa: E402
from app.core.ratelimit import limiter  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Category, Color, Material, User  # noqa: E402
from app.services.users import ensure_roles  # noqa: E402

BACKEND = os.path.dirname(os.path.dirname(__file__))


class FakeVerifier:
    """Tokens look like 'uid', 'uid+mfa' (passed TOTP) or with '+unverified' (email not verified)."""

    def verify(self, token: str) -> VerifiedToken:
        if not token or token == "bad":
            raise InvalidToken("bad token")
        uid, *flags = token.split("+")
        return VerifiedToken(uid=uid, email=None, email_verified="unverified" not in flags,
                             second_factor="totp" if "mfa" in flags else None, claims={})


@pytest.fixture(scope="session", autouse=True)
def migrated():
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND, "alembic"))
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_db(migrated):
    with engine.begin() as conn:
        tables = conn.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename <> 'alembic_version'"
        )).scalars().all()
        conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
    limiter.reset()
    yield


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    app.state.token_verifier = FakeVerifier()
    with TestClient(app) as c:
        yield c
    app.state.token_verifier = None


@pytest.fixture
def world(db):
    roles = ensure_roles(db)

    def make(uid, email, role_names, active=True):
        u = User(firebase_uid=uid, email=email, full_name=uid.title(), is_active=active)
        u.roles = [roles[r] for r in role_names]
        db.add(u)
        return u

    make("admin", "admin@example.com", ["admin"])
    make("admin2", "admin2@example.com", ["admin"])
    make("worker", "worker@example.com", ["worker"])
    make("worker2", "worker2@example.com", ["worker"])
    make("both", "both@example.com", ["admin", "worker"])
    make("disabled", "disabled@example.com", ["worker"], active=False)
    cat = Category(name="Kanjivaram Silk", slug="kanjivaram-silk", region="Tamil Nadu")
    mat = Material(name="Mulberry Silk", slug="mulberry-silk")
    col = Color(name="Rani Pink", slug="rani-pink", hex="#C2185B")
    col2 = Color(name="Emerald", slug="emerald", hex="#1F7A4D")
    db.add_all([cat, mat, col, col2])
    db.commit()
    return {"category_id": cat.id, "material_id": mat.id, "color_id": col.id, "color2_id": col2.id}


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


ADMIN = auth("admin+mfa")
ADMIN2 = auth("admin2+mfa")
WORKER = auth("worker")
WORKER2 = auth("worker2")


def image_bytes(size=(900, 1200), color=(194, 24, 91), fmt="JPEG") -> bytes:
    img = Image.new("RGB", size, color)
    for x in range(0, size[0], 40):  # add detail so it isn't flagged as blank
        img.paste((201, 162, 39), (x, 0, x + 6, size[1]))
    buf = io.BytesIO()
    img.save(buf, fmt)
    return buf.getvalue()


def product_payload(world, **overrides) -> dict:
    data = {
        "name": "Rani Pink Kanjivaram Saree",
        "price": "24500.00",
        "compare_at_price": "28900.00",
        "category_id": world["category_id"],
        "material_id": world["material_id"],
        "primary_color_id": world["color_id"],
        "description": "A rani pink mulberry silk saree with an emerald temple border and a rich zari pallu.",
        "weave_type": "Korvai",
        "border_type": "Temple border",
        "length_m": "6.3",
        "width_m": "1.18",
        "tags": ["Wedding", "Silk"],
    }
    data.update(overrides)
    return data
