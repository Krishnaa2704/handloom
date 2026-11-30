"""Consistent error responses: {"error": {"code", "message", "details", "request_id"}}."""
import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from .observability import REQUEST_ID_HEADER, current_request_id

logger = logging.getLogger("handlooms")


class AppError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details=None, headers: dict | None = None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers
        super().__init__(message)


def not_found(what: str = "Resource") -> AppError:
    return AppError(404, "not_found", f"{what} not found")


def forbidden(message: str = "You do not have permission to do this", code: str = "forbidden") -> AppError:
    return AppError(403, code, message)


def conflict(message: str, code: str = "conflict", details=None) -> AppError:
    return AppError(409, code, message, details)


def bad_request(message: str, code: str = "bad_request", details=None) -> AppError:
    return AppError(400, code, message, details)


def unprocessable(message: str, code: str = "validation_error", details=None) -> AppError:
    return AppError(422, code, message, details)


def _body(code: str, message: str, details=None) -> dict:
    # request_id lets staff match what a customer reports with the server logs.
    return {"error": {"code": code, "message": message, "details": details, "request_id": current_request_id()}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return JSONResponse(
            status_code=exc.status_code, content=_body(exc.code, exc.message, exc.details), headers=exc.headers
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException):
        code = {401: "unauthorized", 403: "forbidden", 404: "not_found", 405: "method_not_allowed"}.get(
            exc.status_code, "http_error"
        )
        message = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return JSONResponse(
            status_code=exc.status_code, content=_body(code, message), headers=getattr(exc, "headers", None)
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError):
        details = [
            {"field": ".".join(str(p) for p in err["loc"] if p != "body"), "message": err["msg"]}
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=_body("validation_error", "Some fields are missing or invalid", details),
        )

    @app.exception_handler(IntegrityError)
    async def _integrity_error(_: Request, exc: IntegrityError):
        logger.warning("Integrity error: %s", exc.orig)
        return JSONResponse(
            status_code=409,
            content=_body("conflict", "This conflicts with an existing record (duplicate or invalid reference)"),
        )

    @app.exception_handler(OperationalError)
    async def _db_down(_: Request, exc: OperationalError):
        logger.error("Database unavailable: %s", exc.orig)
        return JSONResponse(
            status_code=503, content=_body("database_unavailable", "The database is not reachable right now")
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        logger.exception("Unhandled error")
        # This handler runs outside the request middleware, so add the ID header here.
        rid = current_request_id()
        return JSONResponse(
            status_code=500,
            content=_body("internal_error", "Something went wrong on the server"),
            headers={REQUEST_ID_HEADER: rid} if rid else None,
        )
