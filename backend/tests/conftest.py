"""Test setup. Tests always run against PostgreSQL (never SQLite: see CLAUDE.md)."""

import asyncio
import os
from collections.abc import AsyncIterator, Mapping

import pytest
from dotenv import dotenv_values

# Point the app at the test database before anything imports the settings.
_test_url = os.environ.get("TEST_DATABASE_URL") or dotenv_values(".env").get("TEST_DATABASE_URL")
if not _test_url:
    raise RuntimeError("TEST_DATABASE_URL must be set (in the environment or backend/.env)")
os.environ["DATABASE_URL"] = _test_url
os.environ["ENV"] = "test"

import httpx  # noqa: E402
from fastapi import FastAPI  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.db import dispose_engine  # noqa: E402
from app.main import create_app  # noqa: E402


def pytest_asyncio_loop_factories(config: pytest.Config, item: pytest.Item) -> Mapping[str, object]:
    # psycopg's async driver needs a SelectorEventLoop; Windows defaults to Proactor.
    return {"selector": asyncio.SelectorEventLoop}


@pytest.fixture(scope="session")
def app() -> FastAPI:
    get_settings.cache_clear()
    return create_app()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c


@pytest.fixture(scope="session", autouse=True)
async def _dispose_engine_at_end() -> AsyncIterator[None]:
    yield
    await dispose_engine()
