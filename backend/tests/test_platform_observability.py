"""Request IDs, access log, redaction, JSON logs, /ready and the rate limiter interface."""
import json
import logging

import pytest
from sqlalchemy import create_engine
from starlette.requests import Request

from app.core import readiness
from app.core.config import Settings
from app.core.observability import JsonFormatter, RequestContextFilter, accept_request_id, redact
from app.core.ratelimit import InMemoryBackend, RateLimitDecision, RateLimiter, client_ip, limiter
from app.core.errors import AppError


# ---------- request IDs ----------
def test_request_id_generated_and_returned(client):
    r = client.get("/health")
    rid = r.headers["x-request-id"]
    assert len(rid) == 32 and rid != client.get("/health").headers["x-request-id"]


def test_valid_incoming_request_id_is_kept(client):
    r = client.get("/health", headers={"X-Request-ID": "lb-trace-12345678"})
    assert r.headers["x-request-id"] == "lb-trace-12345678"


@pytest.mark.parametrize("bad", ["short", "has space 12345678", "x" * 200, "inject\\nline-123456"])
def test_malformed_incoming_request_id_is_replaced(client, bad):
    r = client.get("/health", headers={"X-Request-ID": bad})
    assert r.headers["x-request-id"] != bad and len(r.headers["x-request-id"]) == 32


def test_error_body_carries_request_id(client, world):
    r = client.get("/admin/dashboard", headers={"X-Request-ID": "req-abcdef123"})
    assert r.status_code == 401
    assert r.json()["error"]["request_id"] == "req-abcdef123"
    assert r.headers["x-request-id"] == "req-abcdef123"
    r = client.get("/products?sort=bogus")
    assert r.json()["error"]["request_id"] == r.headers["x-request-id"]


def test_unhandled_error_returns_request_id(client, monkeypatch):
    from app.main import app

    def boom():
        raise RuntimeError("kaboom with asha@example.com")

    app.add_api_route("/__boom", boom)
    try:
        with __import__("fastapi.testclient").testclient.TestClient(app, raise_server_exceptions=False) as c:
            r = c.get("/__boom", headers={"X-Request-ID": "boom-req-0001"})
        assert r.status_code == 500
        assert r.json()["error"] == {"code": "internal_error", "message": "Something went wrong on the server",
                                     "details": None, "request_id": "boom-req-0001"}
        assert r.headers["x-request-id"] == "boom-req-0001"
    finally:
        app.router.routes[:] = [rt for rt in app.router.routes if getattr(rt, "path", "") != "/__boom"]


def test_access_log_line(client, world, caplog):
    from tests.conftest import WORKER

    with caplog.at_level(logging.INFO, logger="handlooms.access"):
        client.get("/worker/submissions?q=secret-search", headers={**WORKER, "X-Request-ID": "access-log-0001"})
    rec = [r for r in caplog.records if r.name == "handlooms.access"][-1]
    assert rec.method == "GET" and rec.path == "/worker/submissions" and rec.status == 200
    assert rec.user_id is not None and rec.duration_ms >= 0
    assert "secret-search" not in rec.getMessage() and "Bearer" not in rec.getMessage()


def test_probes_are_logged_at_debug_only(client, caplog):
    with caplog.at_level(logging.INFO, logger="handlooms.access"):
        client.get("/health")
    assert not [r for r in caplog.records if r.name == "handlooms.access"]


def test_security_headers_and_hsts_only_when_deployed(client):
    r = client.get("/health")
    assert r.headers["x-frame-options"] == "DENY" and "strict-transport-security" not in r.headers


# ---------- redaction and JSON logs ----------
@pytest.mark.parametrize(
    "raw, leaked, kept",
    [
        ("Authorization: Bearer abc.def-ghi", "abc.def-ghi", "Bearer [redacted]"),
        ("token eyJhbGciOiJSUzI1NiJ9.eyJ1aWQiOiJ4In0.c2lnbmF0dXJl", "eyJhbGciOiJSUzI1NiJ9", "[redacted-token]"),
        ("Key (email)=(asha.rao@example.com) already exists", "asha.rao@", "a***@example.com"),
        ("call +91 98480 01234 today", "98480", "[phone ending 34]"),
        ("phone=9848001234;", "9848001234", "[phone ending 34]"),
        ("/media/ab.jpg?exp=1764447600&sig=deadbeefcafe", "deadbeefcafe", "sig=[redacted]"),
    ],
)
def test_redact(raw, leaked, kept):
    out = redact(raw)
    assert leaked not in out and kept in out


@pytest.mark.parametrize("safe", ["GET /products 200 12ms", "2026-11-29 20:52:01", "request 7f3e98765432109abc",
                                  "price 24500.00 order 1764447600", "product 1234"])
def test_redact_leaves_ordinary_text(safe):
    assert redact(safe) == safe


def test_json_formatter_redacts_and_adds_fields():
    record = logging.LogRecord("handlooms", logging.ERROR, __file__, 1, "Duplicate %s", ("asha@example.com",), None)
    record.status = 409
    RequestContextFilter().filter(record)
    entry = json.loads(JsonFormatter().format(record))
    assert entry["severity"] == "ERROR" and entry["logger"] == "handlooms"
    assert entry["message"] == "Duplicate a***@example.com" and entry["status"] == 409


def test_json_logs_selected_for_deployed_environments():
    assert Settings(_env_file=None, environment="production").json_logs
    assert not Settings(_env_file=None, environment="development").json_logs
    assert Settings(_env_file=None, environment="development", log_format="json").json_logs


def test_accept_request_id():
    assert accept_request_id("abcd-1234") == "abcd-1234"
    assert accept_request_id(None) != accept_request_id(None)


# ---------- /ready ----------
def test_ready_when_migrated(client):
    r = client.get("/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready" and body["database"] == "ok" and body["migrations"] == "current"
    assert body["revision"] == sorted(readiness.expected_heads())


def test_not_ready_when_migrations_pending(client, monkeypatch):
    monkeypatch.setattr(readiness, "expected_heads", lambda: frozenset({"9999_future"}))
    r = client.get("/ready")
    assert r.status_code == 503
    assert r.json()["migrations"] == "pending" and r.json()["expected"] == ["9999_future"]


def test_not_ready_when_database_unreachable(client, monkeypatch):
    dead = create_engine("postgresql+psycopg2://x:y@127.0.0.1:1/none", connect_args={"connect_timeout": 1})
    monkeypatch.setattr(readiness, "_engine", lambda: dead)
    r = client.get("/ready")
    assert r.status_code == 503 and r.json()["database"] == "unreachable"
    assert client.get("/health").status_code == 200  # liveness unchanged


# ---------- rate limiter interface ----------
def test_in_memory_backend_sliding_window():
    now = [1000.0]
    backend = InMemoryBackend(clock=lambda: now[0])
    assert [backend.hit("k", 2, 60).allowed for _ in range(3)] == [True, True, False]
    assert backend.hit("k", 2, 60).retry_after_seconds == 60
    now[0] += 61
    assert backend.hit("k", 2, 60).allowed


def test_in_memory_backend_prunes_idle_keys():
    now = [0.0]
    backend = InMemoryBackend(clock=lambda: now[0], max_keys=3)
    for i in range(3):
        backend.hit(f"ip{i}", 5, 10)
    now[0] = 100.0
    backend.hit("fresh", 5, 10)
    assert len(backend) == 1


def test_limiter_uses_pluggable_backend_and_sets_retry_after():
    class Shared:
        def __init__(self):
            self.keys = []

        def hit(self, key, limit, window_seconds):
            self.keys.append(key)
            return RateLimitDecision(allowed=False, retry_after_seconds=42)

        def reset(self):
            pass

    shared = Shared()
    lim = RateLimiter(shared)
    with pytest.raises(AppError) as err:
        lim.check("enquiry:1.2.3.4", 10, 3600)
    assert err.value.status_code == 429 and err.value.headers == {"Retry-After": "42"}
    assert shared.keys == ["enquiry:1.2.3.4"]


def test_limiter_fails_open_when_backend_is_down():
    class Down:
        def hit(self, *a):
            raise ConnectionError("cache unreachable")

        def reset(self):
            pass

    RateLimiter(Down()).check("k", 1, 60)  # no exception


def test_rate_limited_response_has_retry_after(client, world):
    codes = []
    for _ in range(12):
        r = client.post("/enquiries", json={"name": "Asha", "email": "a@example.com", "message": "hello"})
        codes.append(r.status_code)
    assert codes[-1] == 429 and int(r.headers["retry-after"]) > 0


def _request(xff: list[str], peer="10.0.0.9") -> Request:
    headers = [(b"x-forwarded-for", v.encode()) for v in xff]
    return Request({"type": "http", "headers": headers, "client": (peer, 1234)})


@pytest.mark.parametrize(
    "hops, xff, expected",
    [
        (None, ["1.1.1.1, 2.2.2.2"], "1.1.1.1"),         # legacy: first entry
        (0, ["1.1.1.1, 2.2.2.2"], "10.0.0.9"),            # ignore header
        (2, ["6.6.6.6, 1.1.1.1, 2.2.2.2"], "1.1.1.1"),    # forged left entry ignored
        (2, ["6.6.6.6, 1.1.1.1", "2.2.2.2"], "1.1.1.1"),  # several headers
        (3, ["1.1.1.1"], "1.1.1.1"),                       # shorter than hops
        (2, [], "10.0.0.9"),
    ],
)
def test_client_ip_trusted_hops(monkeypatch, hops, xff, expected):
    from app.core import ratelimit

    monkeypatch.setattr(ratelimit, "get_settings", lambda: Settings(_env_file=None, trusted_proxy_hops=hops))
    assert client_ip(_request(xff)) == expected


def test_client_ip_is_truncated_for_audit_column():
    assert len(client_ip(_request(["x" * 300]))) == 64


def test_global_limiter_still_resettable():
    limiter.reset()
