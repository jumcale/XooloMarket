"""FastAPI app factory."""

import mimetypes
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import health
from app.api.v1 import api_router
from app.core.config import get_settings
from app.core.db import dispose_engine
from app.core.errors import UnhandledErrorMiddleware, register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestIdMiddleware
from app.core.security_headers import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from app.services.uploads import MAX_UPLOAD_BYTES


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="XooloMarket API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )

    # Innermost first: later middleware wraps earlier ones, so a 413 or a 500 still gets CORS
    # headers, security headers and a request ID.
    app.add_middleware(UnhandledErrorMiddleware)
    app.add_middleware(
        BodySizeLimitMiddleware,
        default=settings.max_json_body_bytes,
        # The multipart envelope around an image needs a little room of its own.
        by_path={"/api/v1/uploads/images": MAX_UPLOAD_BYTES + 64 * 1024},
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Requested-With", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(
        SecurityHeadersMiddleware, hsts=settings.is_production, docs_path=app.docs_url
    )
    # Added last so it is outermost: every response, including CORS and errors, gets an ID.
    app.add_middleware(RequestIdMiddleware)

    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(api_router)

    if settings.storage_backend == "local":
        # Some OSes (e.g. Windows) don't map .webp, which would serve images as octet-stream.
        mimetypes.add_type("image/webp", ".webp")
        # In production Caddy serves these files itself, or STORAGE_BACKEND=s3 is set.
        media = Path(settings.media_root)
        media.mkdir(parents=True, exist_ok=True)
        app.mount(settings.media_url_prefix, StaticFiles(directory=media), name="media")
    return app


app = create_app()
