"""Global FastAPI exception classes and standardized JSON error handlers."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy.exc import OperationalError, TimeoutError as DatabaseTimeoutError

from app.schemas.common import ErrorResponse

logger = logging.getLogger(__name__)

DATABASE_UNAVAILABLE_DETAIL = (
    "Cannot connect to the database. Check DATABASE_URL, confirm the Supabase "
    "project is running, and verify network access."
)

_HTTP_STATUS_CODES: dict[int, str] = {
    status.HTTP_400_BAD_REQUEST: "BAD_REQUEST",
    status.HTTP_404_NOT_FOUND: "NOT_FOUND",
    status.HTTP_409_CONFLICT: "CONFLICT",
    status.HTTP_413_CONTENT_TOO_LARGE: "PAYLOAD_TOO_LARGE",
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: "UNSUPPORTED_MEDIA_TYPE",
    status.HTTP_422_UNPROCESSABLE_ENTITY: "VALIDATION_ERROR",
    status.HTTP_429_TOO_MANY_REQUESTS: "TOO_MANY_REQUESTS",
    status.HTTP_502_BAD_GATEWAY: "BAD_GATEWAY",
    status.HTTP_503_SERVICE_UNAVAILABLE: "SERVICE_UNAVAILABLE",
}


class AppError(Exception):
    """Application-level exception rendered as a standard ErrorResponse."""

    def __init__(
        self,
        detail: str,
        code: str = "APPLICATION_ERROR",
        status_code: int = status.HTTP_400_BAD_REQUEST,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        self.code = code
        self.status_code = status_code


class NotFoundError(AppError):
    """Resource not found error (HTTP 404)."""

    def __init__(self, detail: str, code: str = "NOT_FOUND") -> None:
        super().__init__(detail=detail, code=code, status_code=status.HTTP_404_NOT_FOUND)


class ValidationAppError(AppError):
    """Domain validation error (HTTP 400)."""

    def __init__(self, detail: str, code: str = "VALIDATION_ERROR") -> None:
        super().__init__(detail=detail, code=code, status_code=status.HTTP_400_BAD_REQUEST)


class ConflictError(AppError):
    """Resource conflict error (HTTP 409)."""

    def __init__(self, detail: str, code: str = "CONFLICT") -> None:
        super().__init__(detail=detail, code=code, status_code=status.HTTP_409_CONFLICT)


def _error_response(status_code: int, detail: str, code: str) -> JSONResponse:
    payload = ErrorResponse(detail=detail, code=code).model_dump()
    return JSONResponse(status_code=status_code, content=payload)


async def _handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
    return _error_response(exc.status_code, exc.detail, exc.code)


async def _handle_http_exception(
    _request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    code = _HTTP_STATUS_CODES.get(exc.status_code, f"HTTP_{exc.status_code}")
    return _error_response(exc.status_code, str(exc.detail), code)


async def _handle_validation_error(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    first = exc.errors()[0] if exc.errors() else None
    if first:
        loc = ".".join(str(part) for part in first.get("loc", []))
        msg = first.get("msg", "Invalid request parameters")
        detail = f"{loc}: {msg}" if loc else str(msg)
    else:
        detail = "Request validation failed."
    return _error_response(
        status.HTTP_422_UNPROCESSABLE_ENTITY, detail, "VALIDATION_ERROR"
    )


async def _handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled server exception: %s", exc)
    return _error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "An unexpected internal server error occurred.",
        "INTERNAL_SERVER_ERROR",
    )


async def _handle_database_error(_request: Request, exc: Exception) -> JSONResponse:
    logger.warning("Database request failed: %s", type(exc).__name__)
    return _error_response(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        DATABASE_UNAVAILABLE_DETAIL,
        "DATABASE_UNAVAILABLE",
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers on the FastAPI application."""
    app.add_exception_handler(AppError, _handle_app_error)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, _handle_validation_error)  # type: ignore[arg-type]
    app.add_exception_handler(OperationalError, _handle_database_error)  # type: ignore[arg-type]
    app.add_exception_handler(DatabaseTimeoutError, _handle_database_error)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, _handle_unexpected_error)
