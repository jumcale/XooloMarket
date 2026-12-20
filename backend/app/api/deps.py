"""Request-level dependencies: identity from the verified JWT (CLAUDE.md rule 3), CSRF, limits."""

from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.errors import AppError, forbidden, not_authenticated
from app.core.security import InvalidTokenError, decode_access_token
from app.models import User
from app.models.enums import Role
from app.services.auth import is_usable

_bearer = HTTPBearer(auto_error=False)

DbSession = Annotated[AsyncSession, Depends(get_session)]

CSRF_HEADER_VALUE = "xoolomarket"


async def get_optional_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User | None:
    """None for guests. A token that is present but invalid is a 401, never a silent guest, so the
    client knows to refresh."""
    if credentials is None:
        return None
    try:
        user_id = decode_access_token(credentials.credentials)
    except InvalidTokenError as exc:
        raise not_authenticated("invalid_token") from exc
    user = await db.get(User, user_id)
    if user is None or not is_usable(user):
        raise not_authenticated("invalid_token")
    return user


async def get_current_user(
    user: Annotated[User | None, Depends(get_optional_user)],
) -> User:
    if user is None:
        raise not_authenticated()
    return user


async def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    if user.role != Role.admin:
        raise forbidden("admin_only")
    return user


OptionalUser = Annotated[User | None, Depends(get_optional_user)]
CurrentUser = Annotated[User, Depends(get_current_user)]
AdminUser = Annotated[User, Depends(require_admin)]


async def require_csrf_header(
    request: Request,
    x_requested_with: Annotated[str | None, Header()] = None,
) -> None:
    """SPEC §3: cookie-authenticated endpoints need this custom header as well as SameSite=Lax.
    A cross-site form can't set it, and a cross-site fetch can't set it without a CORS preflight
    that only FRONTEND_ORIGIN passes."""
    if x_requested_with != CSRF_HEADER_VALUE:
        raise AppError("csrf_failed", "Missing or invalid X-Requested-With header", 403)
