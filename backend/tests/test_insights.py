"""Dashboard (own data only), market asking prices, and AI listing text (HTTP layer mocked)."""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
import httpx2
import pytest

from app.core.db import get_sessionmaker
from app.core.ratelimit import reset_limits
from app.integrations import llm
from app.models import Listing
from app.services import insights
from tests import api_helpers as h

pytestmark = pytest.mark.usefixtures("clean_db")


# --- dashboard ----------------------------------------------------------------------------------


async def test_dashboard_counts_only_my_data(client: httpx.AsyncClient) -> None:
    me, buyer, stranger = await h.member(), await h.member(), await h.member()
    mine = await h.listing(me, quantity=10, quantity_available=10)
    await h.listing(me, status="draft")
    await h.listing(stranger)
    await h.offer(mine, buyer)
    await h.order(mine, buyer, status="completed", qty=2)  # 140.00 -> payout 133.00
    slsh = await h.listing(me, currency="SLSH", price=Decimal("500000"))
    await h.order(slsh, buyer, status="completed")  # 500000 -> payout 475000.00
    await h.order(mine, buyer, status="in_transit")
    other_listing = await h.listing(stranger)
    await h.order(other_listing, me, status="payment_confirmed")  # I'm the buyer here
    await h.order(other_listing, buyer, status="completed")  # not mine at all

    data = (await client.get("/api/v1/me/dashboard", headers=me.headers)).json()
    assert data["listings_by_status"] == {"published": 2, "draft": 1}
    assert data["open_offers_received"] == 1
    assert data["orders_as_seller"] == {"completed": 2, "in_transit": 1}
    assert data["orders_as_buyer"] == {"payment_confirmed": 1}
    assert data["active_orders"] == 2
    assert data["revenue"] == {"USD": "133.00", "SLSH": "475000.00"}  # never summed together
    assert data["transport_jobs_by_status"] is None


# --- market prices --------------------------------------------------------------------------------


async def test_market_prices_are_asking_prices_grouped_by_currency(
    client: httpx.AsyncClient,
) -> None:
    insights.clear_market_cache()
    seller = await h.member()
    for price in ("60.00", "80.00", "100.00"):
        await h.listing(seller, price=Decimal(price))
    await h.listing(seller, status="sold", price=Decimal("120.00"))
    await h.listing(seller, status="draft", price=Decimal("9999.00"))  # excluded
    await h.listing(seller, currency="SLSH", price=Decimal("600000"))
    await h.listing(seller, region="awdal", district="borama", price=Decimal("50.00"))
    old = await h.listing(seller, price=Decimal("1.00"))
    async with get_sessionmaker()() as db:
        row = await db.get(Listing, old.id)
        assert row is not None
        row.created_at = datetime.now(UTC) - timedelta(days=400)  # outside 6 months
        await db.commit()

    data = (await client.get("/api/v1/market/prices", params={"region": "togdheer"})).json()
    assert data["data_type"] == "asking"
    rows = {(r["species"], r["currency"]): r for r in data["rows"]}
    assert set(rows) == {("goat", "USD"), ("goat", "SLSH")}
    usd = rows[("goat", "USD")]
    assert (usd["avg_price"], usd["min_price"], usd["max_price"], usd["sample_count"]) == (
        "90.00",
        "60.00",
        "120.00",
        4,
    )
    assert rows[("goat", "SLSH")]["sample_count"] == 1

    everywhere = (await client.get("/api/v1/market/prices")).json()
    assert {r["region"] for r in everywhere["rows"]} == {"togdheer", "awdal"}


async def test_market_prices_are_cached(client: httpx.AsyncClient) -> None:
    insights.clear_market_cache()
    seller = await h.member()
    await h.listing(seller)
    first = (await client.get("/api/v1/market/prices")).json()
    await h.listing(seller, price=Decimal("500"))
    second = (await client.get("/api/v1/market/prices")).json()
    assert second == first  # served from the 10-minute cache
    insights.clear_market_cache()
    assert (await client.get("/api/v1/market/prices")).json()["rows"] != first["rows"]


# --- AI listing text ------------------------------------------------------------------------------

AI_BODY = {
    "species": "camel",
    "breed": "Siifdaar",
    "sex": "female",
    "region": "togdheer",
    "notes": "Caano badan",
    "lang": "so",
}
GOOD = {
    "title_en": "Siifdaar milk camel - Burao",
    "title_so": "Hasha Siifdaar ee Burco",
    "description_en": "A female Siifdaar camel. Seller reports good milk.",
    "description_so": "Hal Siifdaar ah. Iibiyuhu wuxuu sheegay caano badan.",
}


def anthropic_reply(text: str, stop_reason: str = "end_turn") -> dict[str, Any]:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-5",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 20},
    }


def writer(handler: Any) -> llm.ClaudeListingWriter:
    transport = httpx2.MockTransport(handler)
    return llm.ClaudeListingWriter(
        "test-key", "claude-opus-5-5", http_client=httpx2.AsyncClient(transport=transport)
    )


async def test_claude_writer_sends_strict_schema_and_validates_reply() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen["url"] = str(request.url)
        seen["headers"] = dict(request.headers)
        seen["body"] = json.loads(request.content)
        return httpx2.Response(200, json=anthropic_reply(json.dumps(GOOD)))

    result = await writer(handler).generate_listing_text({"species": "camel"}, "so")
    assert result.title_so == GOOD["title_so"]
    body = seen["body"]
    assert seen["url"].endswith("/v1/messages")
    assert "test-key" in seen["headers"]["authorization"]
    assert seen["headers"]["anthropic-beta"] == "server-side-fallback-2026-07-01"
    assert not {"temperature", "top_p", "top_k"} & set(seen["body"])
    assert body["model"] == "claude-opus-5-5"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert body["output_config"]["effort"] == "low"
    assert "Do not invent" in body["system"] and "price" in body["system"]


@pytest.mark.parametrize(
    ("reply", "status", "reason"),
    [
        (anthropic_reply('{"title_en": "x"}'), 200, "invalid_json"),
        (anthropic_reply("not json"), 200, "invalid_json"),
        (anthropic_reply("", "refusal"), 200, "refusal"),
        (
            {"type": "error", "error": {"type": "overloaded_error", "message": "busy"}},
            529,
            "http_529",
        ),
    ],
)
async def test_claude_writer_failures_raise_llm_error(
    reply: dict[str, Any], status: int, reason: str
) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(status, json=reply)

    with pytest.raises(llm.LLMError, match=reason):
        await writer(handler).generate_listing_text({"species": "goat"}, "en")


async def test_ai_text_unconfigured_is_503(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(insights, "get_llm_client", lambda: None)
    resp = await client.post(
        "/api/v1/listings/ai-text", json=AI_BODY, headers=(await h.member()).headers
    )
    assert (resp.status_code, h.code(resp)) == (503, "ai_unavailable")


class FakeWriter:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[tuple[dict[str, Any], str]] = []

    async def generate_listing_text(self, attrs: dict[str, Any], lang: str) -> llm.ListingText:
        self.calls.append((attrs, lang))
        if self.fail:
            raise llm.LLMError("timeout")
        return llm.ListingText(**GOOD)


async def test_ai_text_daily_quota(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeWriter()
    monkeypatch.setattr(insights, "get_llm_client", lambda: fake)
    user = await h.member()
    for i in range(insights.AI_DAILY_LIMIT):
        reset_limits()  # the per-minute limit has its own test
        resp = await client.post("/api/v1/listings/ai-text", json=AI_BODY, headers=user.headers)
        assert resp.status_code == 200, resp.text
        assert resp.json()["remaining_today"] == insights.AI_DAILY_LIMIT - i - 1
    reset_limits()
    over = await client.post("/api/v1/listings/ai-text", json=AI_BODY, headers=user.headers)
    assert (over.status_code, h.code(over)) == (429, "ai_quota_exceeded")
    assert len(fake.calls) == insights.AI_DAILY_LIMIT  # the 21st never reached the provider
    assert fake.calls[0] == ({k: v for k, v in AI_BODY.items() if k != "lang"}, "so")

    other = await h.member()  # quotas are per user
    assert (
        await client.post("/api/v1/listings/ai-text", json=AI_BODY, headers=other.headers)
    ).status_code == 200


async def test_failed_ai_calls_do_not_use_quota(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(insights, "get_llm_client", lambda: FakeWriter(fail=True))
    user = await h.member()
    for _ in range(insights.AI_DAILY_LIMIT + 3):
        reset_limits()
        resp = await client.post("/api/v1/listings/ai-text", json=AI_BODY, headers=user.headers)
        assert (resp.status_code, h.code(resp)) == (502, "ai_failed")
    monkeypatch.setattr(insights, "get_llm_client", lambda: FakeWriter())
    ok = await client.post("/api/v1/listings/ai-text", json=AI_BODY, headers=user.headers)
    assert ok.json()["remaining_today"] == insights.AI_DAILY_LIMIT - 1


async def test_ai_text_burst_limit_covers_refunded_failures(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Failed calls don't use the daily quota, so this is what stops endless paid retries."""
    fake = FakeWriter(fail=True)
    monkeypatch.setattr(insights, "get_llm_client", lambda: fake)
    user = await h.member()
    codes = [
        h.code(await client.post("/api/v1/listings/ai-text", json=AI_BODY, headers=user.headers))
        for _ in range(12)
    ]
    assert codes == ["ai_failed"] * 10 + ["rate_limited"] * 2
    assert len(fake.calls) == 10


async def test_ai_text_requires_sign_in(client: httpx.AsyncClient) -> None:
    assert (await client.post("/api/v1/listings/ai-text", json=AI_BODY)).status_code == 401


async def test_llm_disabled_without_config(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "llm_provider", None)
    assert llm.get_llm_client() is None
