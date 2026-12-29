"""Rate limiting with slowapi's limiter (in-memory by default; Redis when REDIS_URL is set).

Limits are enforced from FastAPI dependencies with explicit keys, because some keys need request
data a plain decorator can't see (login is limited per IP *and* email, SPEC §3).
"""

from fastapi import Request
from limits import parse
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings
from app.core.errors import AppError

# PLAN A4.
LOGIN_LIMIT = "5/minute"  # per IP + email (SPEC §3)
REGISTER_LIMIT = "10/hour"  # per IP
UPLOAD_LIMIT = "100/hour"  # per user: decoding images is the most expensive thing we do
# Per user, on top of the daily quota: failed calls are refunded there, so without this a client
# could retry against the paid API without end.
AI_BURST_LIMIT = "10/minute"

_limiter: Limiter | None = None


def get_limiter() -> Limiter:
    global _limiter
    if _limiter is None:
        settings = get_settings()
        _limiter = Limiter(
            key_func=get_remote_address,
            storage_uri=settings.redis_url or "memory://",
            strategy="moving-window",
        )
    return _limiter


def client_ip(request: Request) -> str:
    # Behind the production proxy, uvicorn's --proxy-headers sets request.client from
    # X-Forwarded-For (see backend/Dockerfile); never trust that header directly here.
    return request.client.host if request.client else "unknown"


def enforce(limit: str, scope: str, *identifiers: str) -> None:
    """Count one hit against `limit` for this key; raise 429 when it's exceeded."""
    item = parse(limit)
    if not get_limiter().limiter.hit(item, scope, *identifiers):
        raise AppError(
            "rate_limited",
            "Too many attempts. Please wait and try again.",
            status_code=429,
            details={"retry_after_seconds": item.get_expiry()},
        )


def reset_limits() -> None:
    """Clear all counters (tests only)."""
    get_limiter().reset()
