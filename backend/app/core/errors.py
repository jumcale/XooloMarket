"""The error envelope from SPEC §6: {"code", "message", "details"}."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("app.errors")


class AppError(Exception):
    """Raise from services with a stable snake_case code the frontend maps to both languages."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}
        self.headers = headers


def error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"code": code, "message": message, "details": details or {}}


_HTTP_CODES: dict[int, str] = {
    400: "bad_request",
    401: "not_authenticated",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    415: "unsupported_media_type",
    429: "rate_limited",
}


async def _app_error_handler(_: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, AppError):  # pragma: no cover - registered for this type only
        raise exc
    return JSONResponse(
        error_body(exc.code, exc.message, exc.details),
        status_code=exc.status_code,
        headers=exc.headers,
    )


async def _http_error_handler(_: Request, exc: Exception) -> JSONResponse:
    if not isinstance(
        exc, StarletteHTTPException
    ):  # pragma: no cover - registered for this type only
        raise exc
    code = _HTTP_CODES.get(exc.status_code, "http_error")
    message = exc.detail if isinstance(exc.detail, str) else code
    return JSONResponse(
        error_body(code, message),
        status_code=exc.status_code,
        headers=getattr(exc, "headers", None),
    )


async def _validation_error_handler(_: Request, exc: Exception) -> JSONResponse:
    if not isinstance(
        exc, RequestValidationError
    ):  # pragma: no cover - registered for this type only
        raise exc
    # Report field locations and error types only, never the submitted values.
    fields = [
        {"loc": [str(p) for p in err.get("loc", ())], "type": err.get("type", "invalid")}
        for err in exc.errors()
    ]
    return JSONResponse(
        error_body("validation_error", "Request validation failed", {"fields": fields}),
        status_code=422,
    )


def _internal_error(exc: Exception) -> JSONResponse:
    logger.error("unhandled_error", exc_info=exc, extra={"error_type": type(exc).__name__})
    return JSONResponse(error_body("internal_error", "Internal server error"), status_code=500)


async def _unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
    return _internal_error(exc)


class UnhandledErrorMiddleware:
    """Turns an unexpected exception into the 500 response while the request ID is still known.

    Starlette runs its own handler for `Exception` outside all other middleware, so there the log
    entry has no request ID and the response has neither that ID nor the security headers. That
    handler stays as the last resort for errors in the middleware itself.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            response = _internal_error(exc)
            if started:
                raise  # too late for another response: let the server drop the connection
            await response(scope, receive, send)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.add_exception_handler(Exception, _unhandled_error_handler)


# Common errors raised from services (CLAUDE.md rule 9: stable codes the frontend translates).


def not_authenticated(code: str = "not_authenticated") -> AppError:
    return AppError(
        code, "Authentication required", status_code=401, headers={"WWW-Authenticate": "Bearer"}
    )


def not_found(code: str = "not_found") -> AppError:
    """Also used when a non-party asks for a private resource (SPEC §4: 404, not 403)."""
    return AppError(code, "Not found", status_code=404)


def forbidden(code: str = "forbidden") -> AppError:
    return AppError(code, "You are not allowed to do this", status_code=403)
