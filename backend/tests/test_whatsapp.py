"""integrations/whatsapp.py against a mocked HTTP layer (never the real Meta API)."""

import json

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import get_settings
from app.integrations import whatsapp


@pytest.mark.parametrize(
    ("raw", "normalized"),
    [
        ("+252 63 411 2233", "252634112233"),
        ("00252634112233", "252634112233"),
        ("252-63-411-2233", "252634112233"),
        ("063 411 2233", "252634112233"),  # the local way
        ("634112233", "252634112233"),
        ("+44 7700 900123", "447700900123"),
        ("0123456789", None),  # no country code starts with 0
        ("1234567", None),  # fewer than 8 digits
        ("", None),
        (None, None),
    ],
)
def test_normalize_phone(raw: str | None, normalized: str | None) -> None:
    assert whatsapp.normalize_phone(raw) == normalized


async def test_unconfigured_is_a_noop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "whatsapp_access_token", None)
    result = await whatsapp.send_text("252634112233", "hi")
    assert result == whatsapp.SendResult(False, "whatsapp_not_configured")


@pytest.fixture
def configured(monkeypatch: pytest.MonkeyPatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "whatsapp_access_token", SecretStr("test-token"))
    monkeypatch.setattr(s, "whatsapp_phone_number_id", "1234")
    monkeypatch.setattr(s, "whatsapp_graph_version", "v99.0")


@pytest.mark.usefixtures("configured")
async def test_sends_capped_text() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"messages": [{"id": "wamid.1"}]})

    result = await whatsapp.send_text("+252 63 411 2233", "x" * 1500,
                                      transport=httpx.MockTransport(handler))  # fmt: skip
    assert result.sent
    assert seen["url"] == "https://graph.facebook.com/v99.0/1234/messages"
    assert seen["auth"] == "Bearer test-token"
    body = seen["body"]
    assert isinstance(body, dict)
    assert body["to"] == "252634112233"
    assert len(body["text"]["body"]) == 1000


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize(
    ("handler", "reason"),
    [
        (lambda r: httpx.Response(400, json={"error": "outside 24h window"}), "http_400"),
        (lambda r: (_ for _ in ()).throw(httpx.ConnectError("down")), "network_error"),
    ],
)
async def test_failures_return_results_not_exceptions(handler: object, reason: str) -> None:
    result = await whatsapp.send_text("252634112233", "hi",
                                      transport=httpx.MockTransport(handler))  # type: ignore[arg-type]  # fmt: skip
    assert result == whatsapp.SendResult(False, reason)


@pytest.mark.usefixtures("configured")
async def test_invalid_number_is_skipped() -> None:
    assert (await whatsapp.send_text("123", "hi")).reason == "invalid_phone"


def test_messages_are_somali_first() -> None:
    text = whatsapp.compose("order_paid", order="XM-1")
    so, en = text.split("\n\n")
    assert "la bixiyay" in so and "(Demo)" in so
    assert en.startswith("XooloMarket: Order XM-1 was paid (Demo)")
