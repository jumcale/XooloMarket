"""Auth routes (SPEC §3). Thin: parse, rate-limit, call the service, shape the response."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response, status

from app.api.deps import CurrentUser, DbSession, require_csrf_header
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.ratelimit import LOGIN_LIMIT, REGISTER_LIMIT, client_ip, enforce
from app.core.security import normalize_email
from app.schemas.auth import LoginIn, RegisterIn, TokenOut
from app.schemas.user import MeOut
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "xm_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"  # sent only to refresh/logout, never to the rest of the API

RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE)]


def _set_refresh_cookie(response: Response, session: auth_service.Session) -> None:
    max_age = int((session.refresh_expires_at - datetime.now(UTC)).total_seconds())
    response.set_cookie(
        REFRESH_COOKIE,
        session.refresh_token,
        max_age=max_age,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="lax",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        REFRESH_COOKIE,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="lax",
    )


def _token_out(session: auth_service.Session) -> TokenOut:
    return TokenOut(
        access_token=session.access.token,
        expires_in=session.access.expires_in,
        user=MeOut.model_validate(session.user),
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterIn, request: Request, response: Response, db: DbSession
) -> TokenOut:
    enforce(REGISTER_LIMIT, "register", client_ip(request))
    session = await auth_service.register(db, body)
    _set_refresh_cookie(response, session)
    return _token_out(session)


@router.post("/login")
async def login(body: LoginIn, request: Request, response: Response, db: DbSession) -> TokenOut:
    enforce(LOGIN_LIMIT, "login", client_ip(request), normalize_email(body.email))
    session = await auth_service.login(db, body.email, body.password)
    _set_refresh_cookie(response, session)
    return _token_out(session)


@router.post("/refresh", dependencies=[Depends(require_csrf_header)])
async def refresh(response: Response, db: DbSession, xm_refresh: RefreshCookie = None) -> TokenOut:
    try:
        session = await auth_service.refresh(db, xm_refresh)
    except AppError as exc:
        # Tell the browser to drop a cookie that no longer works. The error handler builds a new
        # response, so the clearing Set-Cookie header travels on the error itself.
        cleared = Response()
        _clear_refresh_cookie(cleared)
        exc.headers = {**(exc.headers or {}), "set-cookie": cleared.headers["set-cookie"]}
        raise
    _set_refresh_cookie(response, session)
    return _token_out(session)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf_header)],
)
async def logout(response: Response, db: DbSession, xm_refresh: RefreshCookie = None) -> None:
    await auth_service.logout(db, xm_refresh)
    _clear_refresh_cookie(response)


@router.get("/me")
async def me(user: CurrentUser) -> MeOut:
    return MeOut.model_validate(user)
