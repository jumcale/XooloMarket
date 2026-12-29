"""Test setup. Tests always run against PostgreSQL (never SQLite: see CLAUDE.md)."""

import asyncio
import os
from collections.abc import AsyncIterator, Iterator, Mapping
from pathlib import Path

import pytest
from dotenv import dotenv_values

# Point the app at the test database before anything imports the settings.
_test_url = os.environ.get("TEST_DATABASE_URL") or dotenv_values(".env").get("TEST_DATABASE_URL")
if not _test_url:
    raise RuntimeError("TEST_DATABASE_URL must be set (in the environment or backend/.env)")
if not (_test_url.rsplit("/", 1)[-1].split("?")[0]).endswith("_test"):
    raise RuntimeError("TEST_DATABASE_URL must name a database ending in _test")
TEST_DATABASE_URL: str = _test_url
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["ENV"] = "test"

import httpx  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.db import dispose_engine, get_engine  # noqa: E402
from app.core.ratelimit import reset_limits  # noqa: E402
from app.integrations.storage import LocalStorage  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parent.parent


def pytest_asyncio_loop_factories(config: pytest.Config, item: pytest.Item) -> Mapping[str, object]:
    # psycopg's async driver needs a SelectorEventLoop; Windows defaults to Proactor.
    return {"selector": asyncio.SelectorEventLoop}


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["database_url"] = TEST_DATABASE_URL
    return cfg


@pytest.fixture(scope="session", autouse=True)
def _migrated_schema() -> Iterator[None]:
    """Rebuild the test schema from the migrations (not create_all) once per run."""
    cfg = alembic_config()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(scope="session")
def app() -> FastAPI:
    get_settings.cache_clear()
    return create_app()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    # https so the client sends Secure cookies (the refresh cookie is Secure unless COOKIE_SECURE
    # is false, and CI leaves it at the default).
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="https://testserver") as c:
        yield c


@pytest.fixture(autouse=True)
def _reset_rate_limits() -> None:
    reset_limits()


@pytest.fixture(autouse=True)
def media_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> LocalStorage:
    """Every test writes uploads to its own temporary folder, never backend/media."""
    storage = LocalStorage(str(tmp_path / "media"), "/media")
    for module in ("app.integrations.storage", "app.services.uploads"):
        monkeypatch.setattr(f"{module}.get_storage", lambda: storage)
    return storage


@pytest.fixture
async def clean_db() -> AsyncIterator[None]:
    """For API tests: requests commit for real, so empty every table afterwards."""
    yield
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    async with get_engine().begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
async def db() -> AsyncIterator[AsyncSession]:
    """A session inside a transaction that is always rolled back, so tests never leak rows.
    Session commits and rollbacks become savepoints."""
    async with get_engine().connect() as conn:
        outer = await conn.begin()
        session = AsyncSession(
            bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield session
        finally:
            await session.close()
            await outer.rollback()


@pytest.fixture(scope="session", autouse=True)
async def _dispose_engine_at_end() -> AsyncIterator[None]:
    yield
    await dispose_engine()
