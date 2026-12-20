"""Registration, login, refresh-token rotation and logout (SPEC §3).

Refresh tokens are opaque random strings; only their SHA-256 is stored. Each login starts a token
*family*. Refreshing revokes the presented token and issues its successor in the same family.
Presenting a token that was already revoked means it was copied or stolen, so the whole family is
revoked and the user must sign in again (PLAN D2).
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, not_authenticated
from app.core.security import (
    AccessToken,
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    normalize_email,
    verify_password,
)
from app.models import RefreshToken, User
from app.models.enums import Role
from app.schemas.auth import RegisterIn

# A just-rotated token presented again within this window is a concurrent refresh, not theft.
ROTATION_GRACE = timedelta(seconds=30)


@dataclass(frozen=True)
class Session:
    """What a successful register/login/refresh hands back to the router."""

    user: User
    access: AccessToken
    refresh_token: str
    refresh_expires_at: datetime


def is_usable(user: User | None) -> bool:
    return user is not None and user.is_active and user.deleted_at is None


async def _issue_refresh(
    db: AsyncSession, user: User, family_id: uuid.UUID, now: datetime
) -> tuple[RefreshToken, str]:
    raw = new_refresh_token()
    row = RefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(raw),
        family_id=family_id,
        expires_at=now + timedelta(days=get_settings().refresh_ttl_days),
    )
    db.add(row)
    await db.flush()
    return row, raw


async def _start_session(db: AsyncSession, user: User) -> Session:
    now = datetime.now(UTC)
    row, raw = await _issue_refresh(db, user, uuid.uuid4(), now)
    return Session(user, create_access_token(user.id, now), raw, row.expires_at)


async def register(db: AsyncSession, data: RegisterIn) -> Session:
    email = normalize_email(data.email)
    if await db.scalar(select(User.id).where(User.email == email)) is not None:
        raise AppError("email_taken", "An account with this email already exists", 409)
    user = User(
        email=email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        preferred_lang=data.preferred_lang.value,
        role=Role.user.value,  # never from the request (CLAUDE.md rule 1)
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:  # lost a race with a concurrent registration
        await db.rollback()
        raise AppError("email_taken", "An account with this email already exists", 409) from exc
    session = await _start_session(db, user)
    await db.commit()
    return session


async def login(db: AsyncSession, email: str, password: str) -> Session:
    user = await db.scalar(select(User).where(User.email == normalize_email(email)))
    # Always run argon2, and give one answer for unknown email, wrong password and disabled account,
    # so the response doesn't reveal which accounts exist.
    password_ok = verify_password(user.password_hash if user else None, password)
    if user is None or not password_ok or not is_usable(user):
        raise AppError("invalid_credentials", "Email or password is incorrect", 401)
    session = await _start_session(db, user)
    await db.commit()
    return session


async def refresh(db: AsyncSession, raw_token: str | None) -> Session:
    if not raw_token:
        raise not_authenticated("refresh_invalid")
    now = datetime.now(UTC)
    # Lock the row: two concurrent refreshes with the same token must not both succeed.
    row = await db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(raw_token))
        .with_for_update()
    )
    if row is None:
        raise not_authenticated("refresh_invalid")

    if row.revoked_at is not None:
        if row.replaced_by is not None and now - row.revoked_at < ROTATION_GRACE:
            # Two tabs refreshed at once with the same cookie, and the other one won. Issue
            # nothing and revoke nothing: the browser already holds the successor, so a retry
            # succeeds (PLAN A16).
            raise not_authenticated("refresh_superseded")
        await _revoke_family(db, row.family_id, now)
        await db.commit()  # the revocation must stick even though the request fails
        raise not_authenticated("refresh_reused")

    user = await db.get(User, row.user_id)
    if row.expires_at <= now or user is None or not is_usable(user):
        await _revoke_family(db, row.family_id, now)
        await db.commit()
        raise not_authenticated("refresh_invalid")

    successor, raw = await _issue_refresh(db, user, row.family_id, now)
    row.revoked_at = now
    row.replaced_by = successor.id
    await db.commit()
    return Session(user, create_access_token(user.id, now), raw, successor.expires_at)


async def logout(db: AsyncSession, raw_token: str | None) -> None:
    """Revoke the presented token's family. Unknown or missing tokens are a no-op."""
    if not raw_token:
        return
    row = await db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(raw_token))
    )
    if row is not None:
        await _revoke_family(db, row.family_id, datetime.now(UTC))
        await db.commit()


async def revoke_all_for_user(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Used by account deletion (SPEC §6) and admin deactivation. Caller commits."""
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


async def _revoke_family(db: AsyncSession, family_id: uuid.UUID, now: datetime) -> None:
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
