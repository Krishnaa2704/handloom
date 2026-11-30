"""Request IDs, structured logs and one access-log line per request.

- Every HTTP request gets an ID: a well-formed incoming ``X-Request-ID`` is kept,
  anything else is replaced by a new one. The ID is returned in the
  ``X-Request-ID`` response header, included in error bodies
  (``app/core/errors.py``) and attached to every log line written while the
  request is handled.
- Staging and production log one JSON object per line (Cloud Logging turns the
  fields into searchable labels; ``severity`` sets the log level). Development
  logs stay human-readable. ``LOG_FORMAT`` overrides the choice.
- All log text passes through :func:`redact`, so bearer tokens, signed-URL
  signatures, e-mail addresses and phone numbers that end up in a message (for
  example a database error quoting a duplicate e-mail) are masked. The access log
  records the path only: never query strings, headers or bodies.
"""
from __future__ import annotations

import contextvars
import json
import logging
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from starlette.datastructures import Headers, MutableHeaders

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Message, Receive, Scope, Send

    from .config import Settings

REQUEST_ID_HEADER = "X-Request-ID"
# Letters, digits and . _ : - only (no spaces or control characters, so an ID can't forge log lines).
_REQUEST_ID_RE = re.compile(r"[A-Za-z0-9._:-]{8,128}")
_request_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)

access_logger = logging.getLogger("handlooms.access")


# ---------- request IDs ----------
def current_request_id() -> str | None:
    """The ID of the request being handled, or None outside a request."""
    return _request_id.get()


def new_request_id() -> str:
    return uuid.uuid4().hex


def accept_request_id(value: str | None) -> str:
    """Keep a well-formed incoming ID (so a proxy's ID links the logs); otherwise make one."""
    if value and _REQUEST_ID_RE.fullmatch(value):
        return value
    return new_request_id()


# ---------- redaction ----------
_SECRET_PARAM_RE = re.compile(
    r"(?i)\b(sig|signature|token|id_token|access_token|api_key|apikey|key|password|passwd|secret)=([^&\s\"']+)"
)
_BEARER_RE = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+")
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]*")
_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})\b")
# +<country><number> with optional single spaces or dashes, or an Indian mobile number
# (optionally prefixed by 91 or 0). Digits glued to letters (IDs, hashes) don't match.
_PHONE_RE = re.compile(
    r"(?<![\w+])(?:\+\d(?:[ -]?\d){7,14}|(?:(?:91|0)[ -]?)?[6-9]\d{4}[ -]?\d{5})(?![\w])"
)


def mask_phone(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    return f"[phone ending {digits[-2:]}]"


def redact(text: str) -> str:
    """Mask credentials and personal contact details in free text before it is logged."""
    if not text:
        return text
    text = _BEARER_RE.sub("Bearer [redacted]", text)
    text = _JWT_RE.sub("[redacted-token]", text)
    text = _SECRET_PARAM_RE.sub(lambda m: f"{m.group(1)}=[redacted]", text)
    text = _EMAIL_RE.sub(lambda m: f"{m.group(1)}***@{m.group(2)}", text)
    return _PHONE_RE.sub(mask_phone, text)


# ---------- logging ----------
_STANDARD_ATTRS = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message", "asctime", "request_id"}


class RequestContextFilter(logging.Filter):
    """Adds `request_id` to every record and redacts the formatted message."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id.get()
        try:
            message = record.getMessage()
        except Exception:  # a broken format string must not lose the log line
            message = str(record.msg)
        record.msg, record.args = redact(message), None
        return True


class PlainFormatter(logging.Formatter):
    def __init__(self) -> None:
        super().__init__("%(asctime)s %(levelname)s %(name)s%(rid)s: %(message)s")

    def format(self, record: logging.LogRecord) -> str:
        rid = getattr(record, "request_id", None)
        record.rid = f" [{rid[:8]}]" if rid else ""
        return super().format(record)

    def formatException(self, ei) -> str:  # noqa: N802 (logging API name)
        return redact(super().formatException(ei))


class JsonFormatter(logging.Formatter):
    """One JSON object per line, with Cloud Logging's field names."""

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="milliseconds"),
            "severity": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        rid = getattr(record, "request_id", None)
        if rid:
            entry["request_id"] = rid
        for key, value in record.__dict__.items():
            if key not in _STANDARD_ATTRS and not key.startswith("_") and key != "rid":
                entry[key] = value
        if record.exc_info:
            entry["exception"] = redact(self.formatException(record.exc_info))
        if record.stack_info:
            entry["stack"] = redact(self.formatStack(record.stack_info))
        return json.dumps(entry, default=str, ensure_ascii=False)


def configure_logging(settings: Settings) -> None:
    """Send all logs (ours, uvicorn's, SQLAlchemy's) through one handler on stdout. Idempotent."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, "_handlooms", False):
            root.removeHandler(handler)
    handler = logging.StreamHandler(sys.stdout)
    handler._handlooms = True  # type: ignore[attr-defined]
    handler.addFilter(RequestContextFilter())
    handler.setFormatter(JsonFormatter() if settings.json_logs else PlainFormatter())
    root.addHandler(handler)
    root.setLevel(settings.log_level.upper())
    # uvicorn installs its own plain-text handlers; route its records through ours instead.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        lg = logging.getLogger(name)
        lg.handlers.clear()
        lg.propagate = True
    # Our access log replaces uvicorn's, which includes query strings.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


# ---------- middleware ----------
BASE_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "DENY",
}
HSTS_VALUE = "max-age=31536000; includeSubDomains"


class RequestContextMiddleware:
    """Pure ASGI middleware: request ID, security headers and the access log line.

    Install it last (outermost) so every other middleware and handler sees the ID.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        hsts: bool = False,
        quiet_paths: tuple[str, ...] = ("/health", "/ready"),
    ) -> None:
        self.app = app
        self.headers = dict(BASE_SECURITY_HEADERS)
        if hsts:
            self.headers["Strict-Transport-Security"] = HSTS_VALUE
        self.quiet_paths = quiet_paths

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = accept_request_id(Headers(scope=scope).get(REQUEST_ID_HEADER))
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        token = _request_id.set(request_id)
        started = time.perf_counter()
        status = {"code": 500}

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
                headers = MutableHeaders(scope=message)
                headers[REQUEST_ID_HEADER] = request_id
                for name, value in self.headers.items():
                    if name not in headers:
                        headers[name] = value
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception:
            self._log(scope, state, 500, started)
            # Keep the ID set: the outermost error handler still adds it to the 500 response.
            raise
        self._log(scope, state, status["code"], started)
        _request_id.reset(token)

    def _log(self, scope: Scope, state: dict, status: int, started: float) -> None:
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        path = redact((scope.get("root_path", "") + scope.get("path", ""))[:300])
        user_id = state.get("user_id")
        if status >= 500:
            level = logging.ERROR
        elif path in self.quiet_paths:
            level = logging.DEBUG
        else:
            level = logging.INFO
        if not access_logger.isEnabledFor(level):
            return
        method = scope.get("method", "")
        access_logger.log(
            level,
            "%s %s %s %.0fms%s",
            method,
            path,
            status,
            duration_ms,
            f" user={user_id}" if user_id is not None else "",
            extra={"method": method, "path": path, "status": status, "duration_ms": duration_ms, "user_id": user_id},
        )
