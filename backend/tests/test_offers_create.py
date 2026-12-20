"""SPEC §5 offer creation rules, plus notifications and the after-commit WhatsApp side effect."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import select

from app.core.db import get_sessionmaker
from app.integrations import whatsapp
from app.lib.ids import business_today
from app.models import Notification, Offer
from tests import api_helpers as h

pytestmark = pytest.mark.usefixtures("clean_db")


def body(**overrides: Any) -> dict[str, Any]:
    return {"quantity": 2, "amount": "130.00"} | overrides


async def post(client: httpx.AsyncClient, listing_id: object, who: h.Member, **kw: Any) -> Any:
    return await client.post(f"/api/v1/listings/{listing_id}/offers", json=body(**kw),
                             headers=who.headers)  # fmt: skip


async def test_create_offer(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    item = await h.listing(seller, currency="SLSH")
    resp = await post(client, item.id, buyer, message="Ma iibinaysaa?", delivery_required=True)
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert (data["status"], data["currency"], data["seller"]["id"]) == (
        "pending", "SLSH", str(seller.id),
    )  # currency and seller come from the listing  # fmt: skip
    assert data["allowed_actions"] == ["withdraw"]
    async with get_sessionmaker()() as db:
        note = await db.scalar(select(Notification).where(Notification.user_id == seller.id))
    assert note is not None and note.type == "offer_received"


async def test_own_listing_forbidden(client: httpx.AsyncClient) -> None:
    seller = await h.member()
    item = await h.listing(seller)
    resp = await post(client, item.id, seller)
    assert (resp.status_code, h.code(resp)) == (403, "own_listing")


@pytest.mark.parametrize(
    ("listing_fields", "offer_fields", "status", "code"),
    [
        ({"status": "reserved", "quantity_available": 0}, {}, 409, "listing_unavailable"),
        ({"status": "sold"}, {}, 409, "listing_unavailable"),
        ({"quantity_available": 1}, {"quantity": 2}, 409, "quantity_unavailable"),
        ({"price_type": "fixed"}, {"amount": "139.99"}, 422, "fixed_price"),
        ({}, {"amount": "0"}, 422, "validation_error"),
        ({}, {"amount": "1000000000.01"}, 422, "validation_error"),
        ({}, {"amount": "1.001"}, 422, "validation_error"),
        ({}, {"quantity": 0}, 422, "validation_error"),
        ({}, {"message": "x" * 501}, 422, "validation_error"),
    ],
)
async def test_creation_rules(
    client: httpx.AsyncClient,
    listing_fields: dict[str, Any],
    offer_fields: dict[str, Any],
    status: int,
    code: str,
) -> None:
    item = await h.listing(await h.member(), **listing_fields)
    resp = await post(client, item.id, await h.member(), **offer_fields)
    assert (resp.status_code, h.code(resp)) == (status, code), resp.text


async def test_fixed_price_exact_amount_accepted(client: httpx.AsyncClient) -> None:
    item = await h.listing(await h.member(), price_type="fixed", price=Decimal("70.00"))
    resp = await post(client, item.id, await h.member(), amount="140.00")
    assert resp.status_code == 201


async def test_desired_date_today_or_later(client: httpx.AsyncClient) -> None:
    item = await h.listing(await h.member())
    today = business_today().date()
    buyer = await h.member()
    past = await post(client, item.id, buyer, desired_date=str(today - timedelta(days=1)))
    assert (past.status_code, h.code(past)) == (422, "invalid_date")
    ok = await post(client, item.id, buyer, desired_date=str(today))
    assert ok.status_code == 201


async def test_one_open_offer_per_buyer(client: httpx.AsyncClient) -> None:
    item = await h.listing(await h.member())
    buyer = await h.member()
    assert (await post(client, item.id, buyer)).status_code == 201
    dup = await post(client, item.id, buyer)
    assert (dup.status_code, h.code(dup)) == (409, "duplicate_offer")


async def test_draft_listing_is_invisible(client: httpx.AsyncClient) -> None:
    item = await h.listing(await h.member(), status="draft")
    resp = await post(client, item.id, await h.member())
    assert resp.status_code == 404


async def test_guest_cannot_offer(client: httpx.AsyncClient) -> None:
    item = await h.listing(await h.member())
    resp = await client.post(f"/api/v1/listings/{item.id}/offers", json=body())
    assert resp.status_code == 401


async def test_whatsapp_runs_after_commit_and_never_fails_the_request(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str | None, str]] = []

    async def broken_send(to: str | None, text: str, **_: Any) -> whatsapp.SendResult:
        # By the time this runs, the offer must already be committed.
        async with get_sessionmaker()() as db:
            assert await db.scalar(select(Offer.id)) is not None
        calls.append((to, text))
        raise RuntimeError("Meta API down")

    monkeypatch.setattr(whatsapp, "send_text", broken_send)
    item = await h.listing(await h.member())
    resp = await post(client, item.id, await h.member())
    assert resp.status_code == 201
    assert len(calls) == 1
    to, text = calls[0]
    assert to == "252634112233"
    assert text.index("Dalab cusub") < text.index("New offer")  # Somali first


async def test_offer_rate_limit(client: httpx.AsyncClient) -> None:
    buyer = await h.member()
    seller = await h.member()
    for _ in range(20):
        item = await h.listing(seller)
        assert (await post(client, item.id, buyer)).status_code == 201
    item = await h.listing(seller)
    resp = await post(client, item.id, buyer)
    assert (resp.status_code, h.code(resp)) == (429, "rate_limited")
