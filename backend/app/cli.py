"""Admin CLI (SPEC §3: the first admin is created here; there is no self-promotion endpoint).

    python -m app.cli create-admin --email admin@example.com --name "Admin Name"

The password is read from the ADMIN_PASSWORD environment variable, or prompted for without echo.
It is never accepted as a command-line argument (that would land in shell history).
"""

import argparse
import asyncio
import getpass
import os
import sys

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import MIN_PASSWORD_LENGTH, hash_password, normalize_email
from app.models import User
from app.models.enums import Role


class CliError(Exception):
    pass


async def create_admin(session: AsyncSession, email: str, full_name: str, password: str) -> User:
    """Create an admin account. Refuses an existing email: promoting an account is a deliberate
    database operation, not something this command does silently."""
    email = normalize_email(email)
    if "@" not in email:
        raise CliError("invalid email")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise CliError(f"password must be at least {MIN_PASSWORD_LENGTH} characters")
    if not full_name.strip():
        raise CliError("name is required")
    if await session.scalar(select(User.id).where(User.email == email)) is not None:
        raise CliError(f"a user with email {email} already exists")
    user = User(
        email=email,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        role=Role.admin.value,
    )
    session.add(user)
    await session.flush()
    return user


def _read_password() -> str:
    from_env = os.environ.get("ADMIN_PASSWORD")
    if from_env:
        return from_env
    first = getpass.getpass("Admin password: ")
    if getpass.getpass("Repeat password: ") != first:
        raise CliError("passwords do not match")
    return first


async def _create_admin_cmd(email: str, name: str) -> None:
    from app.core.db import dispose_engine, get_sessionmaker

    password = _read_password()
    async with get_sessionmaker()() as session:
        user = await create_admin(session, email, name, password)
        await session.commit()
    await dispose_engine()
    print(f"Created admin {user.email}")  # noqa: T201


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    admin = sub.add_parser("create-admin", help="create the first admin account")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    args = parser.parse_args(argv)

    try:
        if args.command == "create-admin":
            asyncio.run(
                _create_admin_cmd(args.email, args.name), loop_factory=asyncio.SelectorEventLoop
            )
    except CliError as exc:
        print(f"error: {exc}", file=sys.stderr)  # noqa: T201
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
