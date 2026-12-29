"""Start the API for the browser tests, on its own freshly created database.

    python scripts/e2e_api.py        (Playwright runs this; see frontend/playwright.config.ts)

It uses the server and login from TEST_DATABASE_URL, but always the database named below, which it
drops and recreates. It leaves the backend folder first, so a developer's .env (which may hold real
WhatsApp or AI keys) is not read.
"""

import asyncio
import os
import secrets
import sys
import tempfile
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from sqlalchemy import create_engine, make_url, text

BACKEND = Path(__file__).resolve().parent.parent
DATABASE = "xoolomarket_e2e_test"


async def create_admin(email: str, password: str) -> None:
    from app.cli import create_admin as create
    from app.core.db import dispose_engine, get_sessionmaker

    async with get_sessionmaker()() as db:
        await create(db, email, "E2E Admin", password)
        await db.commit()
    await dispose_engine()  # it belongs to this event loop; the server has its own


def main() -> None:
    test_url = os.environ.get("TEST_DATABASE_URL") or dotenv_values(BACKEND / ".env").get(
        "TEST_DATABASE_URL"
    )
    if not test_url:
        sys.exit("TEST_DATABASE_URL must be set (in the environment or backend/.env)")
    engine = create_engine(make_url(test_url), isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{DATABASE}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{DATABASE}"'))
    engine.dispose()

    work = tempfile.mkdtemp(prefix="xoolomarket-e2e-")
    os.chdir(work)
    os.environ.update(
        ENV="test",
        DATABASE_URL=make_url(test_url)
        .set(database=DATABASE)
        .render_as_string(hide_password=False),
        JWT_SECRET=secrets.token_urlsafe(48),
        MEDIA_ROOT=str(Path(work) / "media"),
        STORAGE_BACKEND="local",
    )
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(config, "head")
    asyncio.run(
        create_admin(os.environ["E2E_ADMIN_EMAIL"], os.environ["E2E_ADMIN_PASSWORD"]),
        loop_factory=asyncio.SelectorEventLoop,
    )
    uvicorn.run("app.main:app", port=8001, loop="app.core.loop:selector_loop_factory")


if __name__ == "__main__":
    main()
