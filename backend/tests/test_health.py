import httpx
import pytest

from app.core import db


async def test_healthz_is_ok(client: httpx.AsyncClient) -> None:
    resp = await client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


async def test_readyz_reaches_postgres(client: httpx.AsyncClient) -> None:
    resp = await client.get("/readyz")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"status": "ready"}


async def test_readyz_reports_503_when_db_unreachable(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlalchemy.ext.asyncio import create_async_engine

    # Port 1 is never a Postgres server; the engine fails to connect quickly.
    bad = create_async_engine(
        "postgresql+psycopg://nobody:nothing@127.0.0.1:1/none", connect_args={"connect_timeout": 2}
    )
    monkeypatch.setattr("app.api.health.get_engine", lambda: bad)
    try:
        resp = await client.get("/readyz")
    finally:
        await bad.dispose()
    assert resp.status_code == 503
    assert resp.json()["code"] == "db_unavailable"


async def test_test_suite_uses_the_test_database() -> None:
    url = db.get_engine().url
    assert url.get_backend_name() == "postgresql"
    assert url.database is not None and url.database.endswith("_test")
