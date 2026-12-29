"""Prompt 8 hardening: security headers, body limits, rate limits, S3 storage, clean logs."""

import io
import json
import logging
import sys
from collections.abc import AsyncIterator, Iterator
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.ratelimit import UPLOAD_LIMIT
from app.main import create_app
from app.services import uploads
from tests import api_helpers as h

pytestmark = pytest.mark.usefixtures("clean_db")


# --- headers ------------------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["/healthz", "/api/v1/listings", "/api/v1/nope", "/api/v1/me"])
async def test_every_response_has_security_headers(client: httpx.AsyncClient, path: str) -> None:
    headers = (await client.get(path)).headers
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "default-src 'none'" in headers["content-security-policy"]
    assert "strict-transport-security" not in headers  # production only
    if path.startswith("/api/"):
        assert headers["cache-control"] == "no-store"


async def test_production_sends_hsts_and_hides_docs(monkeypatch: pytest.MonkeyPatch) -> None:
    prod = Settings(
        _env_file=None,
        env="production",
        jwt_secret=SecretStr("x" * 40),
        cookie_secure=True,
        storage_backend="s3",
    )
    monkeypatch.setattr("app.main.get_settings", lambda: prod)
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="https://testserver") as c:
        assert "max-age=31536000" in (await c.get("/healthz")).headers["strict-transport-security"]
        for path in ("/docs", "/openapi.json"):
            assert (await c.get(path)).status_code == 404


async def test_blank_env_values_count_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("S3_REGION", "")
    monkeypatch.setenv("REDIS_URL", "")
    settings = Settings(_env_file=None)
    assert settings.s3_region is None
    assert settings.redis_url is None


# --- request size -------------------------------------------------------------------------------


async def test_large_json_is_rejected_by_content_length(client: httpx.AsyncClient) -> None:
    body = b"x" * (get_settings().max_json_body_bytes + 1)
    resp = await client.post("/api/v1/auth/login", content=body)
    assert (resp.status_code, h.code(resp)) == (413, "payload_too_large")
    assert resp.headers["x-request-id"]


async def test_large_chunked_body_is_cut_off(client: httpx.AsyncClient) -> None:
    sent = 0

    async def chunks() -> AsyncIterator[bytes]:
        nonlocal sent
        for _ in range(100):
            sent += 1
            yield b"x" * 100_000

    resp = await client.post(
        "/api/v1/auth/login", content=chunks(), headers={"Content-Type": "application/json"}
    )
    assert (resp.status_code, h.code(resp)) == (413, "payload_too_large")


async def test_uploads_may_be_larger_than_json_but_not_endless(client: httpx.AsyncClient) -> None:
    member = await h.member()
    url = "/api/v1/uploads/images"

    def file(size: int) -> dict[str, Any]:
        return {"file": ("a.jpg", b"x" * size, "image/jpeg")}

    under = await client.post(url, files=file(2_000_000), headers=member.headers)
    assert h.code(under) == "unsupported_image_type"  # got past the size check
    over = await client.post(url, files=file(9_000_000), headers=member.headers)
    assert (over.status_code, h.code(over)) == (413, "payload_too_large")


# --- rate limits --------------------------------------------------------------------------------


async def test_uploads_are_rate_limited_per_user(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert UPLOAD_LIMIT == "100/hour"
    monkeypatch.setattr(uploads, "UPLOAD_LIMIT", "2/hour")
    first, second = await h.member(), await h.member()

    async def upload(who: h.Member) -> str:
        resp = await client.post(
            "/api/v1/uploads/images",
            files={"file": ("a.jpg", b"not an image", "image/jpeg")},
            headers=who.headers,
        )
        return h.code(resp)

    assert [await upload(first) for _ in range(3)] == [
        "unsupported_image_type",
        "unsupported_image_type",
        "rate_limited",
    ]
    assert await upload(second) == "unsupported_image_type"


# --- image decoding -----------------------------------------------------------------------------


async def test_only_the_three_supported_decoders_are_used() -> None:
    """Pillow has decoders for dozens of formats; ours must never try the others."""
    from PIL import Image, UnidentifiedImageError

    out = io.BytesIO()
    Image.new("RGB", (4, 4)).save(out, "TIFF")
    with pytest.raises(UnidentifiedImageError):
        uploads._reencode(out.getvalue(), 100)


# --- S3 (a fake client: no real bucket is available here) ----------------------------------------


@pytest.mark.parametrize("public", ["https://cdn.example.test/", None])
async def test_s3_storage_calls(monkeypatch: pytest.MonkeyPatch, public: str | None) -> None:
    calls: list[tuple[str, dict[str, Any]]] = []

    class FakeS3:
        def put_object(self, **kw: Any) -> None:
            calls.append(("put", kw))

        def delete_object(self, **kw: Any) -> None:
            calls.append(("delete", kw))

        def generate_presigned_url(self, op: str, **kw: Any) -> str:
            return f"https://signed.test/{kw['Params']['Key']}?expires={kw['ExpiresIn']}"

    monkeypatch.setitem(sys.modules, "boto3", SimpleNamespace(client=lambda *a, **k: FakeS3()))
    from app.integrations.storage import S3Storage

    storage = S3Storage(
        Settings(_env_file=None, storage_backend="s3", s3_bucket="b", s3_public_base_url=public)
    )
    await storage.put("uploads/x.webp", b"data", "image/webp")
    await storage.delete("uploads/x.webp")
    # No ACL: Cloudflare R2 and new AWS buckets reject it.
    assert calls == [
        (
            "put",
            {"Bucket": "b", "Key": "uploads/x.webp", "Body": b"data", "ContentType": "image/webp"},
        ),
        ("delete", {"Bucket": "b", "Key": "uploads/x.webp"}),
    ]
    assert storage.url("uploads/x.webp") == (
        "https://cdn.example.test/uploads/x.webp"
        if public
        else "https://signed.test/uploads/x.webp?expires=3600"
    )


# --- logs ---------------------------------------------------------------------------------------


@pytest.fixture
def log_output() -> Iterator[io.StringIO]:
    """Everything the real production handler writes, with other tests' handlers restored after."""
    root = logging.getLogger()
    before = root.handlers
    configure_logging("DEBUG")
    out = io.StringIO()
    handler = root.handlers[0]
    assert isinstance(handler, logging.StreamHandler)
    handler.setStream(out)
    # Running the migrations in this process (conftest) switched off loggers that already existed.
    for name in ("app.request", "app.errors"):
        logging.getLogger(name).disabled = False
    yield out
    root.handlers = before
    root.setLevel(logging.WARNING)


async def test_no_personal_data_in_logs(client: httpx.AsyncClient, log_output: io.StringIO) -> None:
    email, password, phone = "private.person@example.test", "a-long-passphrase", "252634777888"
    creds = {"email": email, "password": password}
    signup = await client.post("/api/v1/auth/register", json=creds | {"full_name": "Qof Gaar Ah"})
    token = signup.json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    await client.post("/api/v1/auth/register", json=creds | {"full_name": "Again"})
    await client.post("/api/v1/auth/login", json={"email": email, "password": "wrong-password"})
    await client.patch("/api/v1/me", json={"phone": phone}, headers=auth)
    await client.get(f"/api/v1/listings?q={email}", headers=auth)
    item = await h.listing(await h.member())
    await client.get(f"/api/v1/listings/{item.id}/contact", headers=auth)

    text = log_output.getvalue()
    assert text.count('"message": "request"') >= 6  # the log was really captured
    refresh = signup.cookies["xm_refresh"]
    for secret in (email, password, "wrong-password", phone, token, refresh, "Qof Gaar Ah"):
        assert secret not in text


async def test_unhandled_database_error_logs_where_but_not_what(log_output: io.StringIO) -> None:
    app = FastAPI()
    from app.core.errors import register_error_handlers

    register_error_handlers(app)

    @app.get("/boom")
    async def boom() -> None:
        try:
            raise ValueError("Key (email)=(private.person@example.test) already exists.")
        except ValueError as exc:
            raise IntegrityError(
                "INSERT INTO users", {"phone": "252634777888"}, Exception("private.person")
            ) from exc

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="https://testserver") as c:
        assert (await c.get("/boom")).status_code == 500
    text = log_output.getvalue()
    assert "private.person" not in text
    assert "252634777888" not in text
    record = next(json.loads(x) for x in text.splitlines() if "unhandled_error" in x)
    assert "sqlalchemy.exc.IntegrityError" in record["exc_info"]
    assert "in boom" in record["exc_info"]  # still enough to find the bug
    assert "builtins.ValueError" in record["exc_info"]


async def test_server_error_can_be_traced_by_its_request_id(
    client: httpx.AsyncClient, log_output: io.StringIO, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The ID a user can report is in the response and in the log entry with the traceback."""

    async def broken(*_: Any, **__: Any) -> None:
        raise RuntimeError("private.person@example.test")

    monkeypatch.setattr("app.services.listings.detail", broken)
    item = await h.listing(await h.member())
    resp = await client.get(f"/api/v1/listings/{item.id}", headers={"X-Request-ID": "report-me-1"})
    assert (resp.status_code, h.code(resp)) == (500, "internal_error")
    assert resp.headers["x-request-id"] == "report-me-1"
    assert resp.headers["x-content-type-options"] == "nosniff"

    text = log_output.getvalue()
    assert "private.person" not in text
    entries = [json.loads(x) for x in text.splitlines() if "report-me-1" in x]
    assert sorted(e["message"] for e in entries) == ["request", "unhandled_error"]
    error = next(e for e in entries if e["message"] == "unhandled_error")
    assert "in broken" in error["exc_info"]


async def test_error_after_the_response_started_is_logged_and_raised(
    log_output: io.StringIO,
) -> None:
    from app.core.errors import UnhandledErrorMiddleware

    sent: list[Any] = []

    async def half_done(scope: Any, receive: Any, send: Any) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        raise RuntimeError("broke halfway")

    async def send(message: Any) -> None:
        sent.append(message)

    async def receive() -> Any:
        return {"type": "http.request"}

    with pytest.raises(RuntimeError):
        await UnhandledErrorMiddleware(half_done)({"type": "http"}, receive, send)
    assert len(sent) == 1  # no second response start
    assert "unhandled_error" in log_output.getvalue()
