"""The error envelope (SPEC §6) and request-ID behavior."""

import httpx
from fastapi import FastAPI
from pydantic import BaseModel

from app.core.errors import AppError
from app.main import create_app


class _Body(BaseModel):
    amount: int


def _app_with_probe_routes() -> FastAPI:
    app = create_app()

    @app.get("/_probe/app-error")
    async def app_error() -> None:
        raise AppError("listing_unavailable", "Listing is no longer available", 409, {"x": 1})

    @app.post("/_probe/validate")
    async def validate(body: _Body) -> dict[str, int]:
        return {"amount": body.amount}

    @app.get("/_probe/boom")
    async def boom() -> None:
        raise RuntimeError("secret detail that must not leak")

    return app


async def _client() -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=_app_with_probe_routes(), raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://testserver")


async def test_app_error_uses_envelope() -> None:
    async with await _client() as c:
        resp = await c.get("/_probe/app-error")
    assert resp.status_code == 409
    assert resp.json() == {
        "code": "listing_unavailable",
        "message": "Listing is no longer available",
        "details": {"x": 1},
    }


async def test_unknown_route_is_404_envelope(client: httpx.AsyncClient) -> None:
    resp = await client.get("/api/v1/does-not-exist")
    assert resp.status_code == 404
    body = resp.json()
    assert body["code"] == "not_found"
    assert set(body) == {"code", "message", "details"}


async def test_validation_error_hides_submitted_values() -> None:
    async with await _client() as c:
        resp = await c.post("/_probe/validate", json={"amount": "secret-value"})
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "validation_error"
    assert body["details"]["fields"][0]["loc"] == ["body", "amount"]
    assert "secret-value" not in resp.text


async def test_unhandled_error_is_generic_500() -> None:
    async with await _client() as c:
        resp = await c.get("/_probe/boom")
    assert resp.status_code == 500
    assert resp.json()["code"] == "internal_error"
    assert "secret detail" not in resp.text


async def test_request_id_is_generated_and_echoed(client: httpx.AsyncClient) -> None:
    generated = await client.get("/healthz")
    assert len(generated.headers["x-request-id"]) == 32

    echoed = await client.get("/healthz", headers={"X-Request-ID": "abc-123"})
    assert echoed.headers["x-request-id"] == "abc-123"


async def test_malformed_request_id_is_replaced(client: httpx.AsyncClient) -> None:
    resp = await client.get("/healthz", headers={"X-Request-ID": "bad id with spaces"})
    assert resp.headers["x-request-id"] != "bad id with spaces"


async def test_cors_allows_only_frontend_origin(client: httpx.AsyncClient) -> None:
    ok = await client.options(
        "/healthz",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"

    bad = await client.options(
        "/healthz",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in bad.headers
