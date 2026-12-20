"""Every allowed and forbidden offer transition (SPEC §5), over HTTP, for every actor.

Expected outcome, from the one transition table in services/offers.py:
- outsider (not buyer, seller or admin) -> 404 (SPEC §4)
- (status, action) not in the table     -> 409 invalid_transition
- in the table, wrong actor or admin    -> 403 not_your_action
- in the table, right actor             -> 200 and the new status
"""

from decimal import Decimal

import httpx
import pytest
from sqlalchemy import func, select

from app.core.db import get_sessionmaker
from app.models import Listing, Offer, OfferEvent, Order, OrderEvent
from app.models.enums import OfferStatus
from app.services.offers import TRANSITIONS, Party
from tests import api_helpers as h

pytestmark = pytest.mark.usefixtures("clean_db")

ACTIONS = ["accept", "reject", "counter", "withdraw", "withdraw_counter"]
ACTORS = ["buyer", "seller", "admin", "outsider"]


def expected(status: OfferStatus, action: str, actor: str) -> tuple[int, str | None]:
    if actor == "outsider":
        return 404, None
    transition = TRANSITIONS.get((status, action))
    if transition is None:
        return 409, None
    if actor != transition.actor.value:
        return 403, None
    return 200, transition.to.value


@pytest.mark.parametrize("actor", ACTORS)
@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("status", list(OfferStatus))
async def test_transition_matrix(
    client: httpx.AsyncClient, status: OfferStatus, action: str, actor: str
) -> None:
    seller, buyer = await h.member(), await h.member()
    people = {"seller": seller, "buyer": buyer, "admin": await h.member("admin"),
              "outsider": await h.member()}  # fmt: skip
    item = await h.listing(seller)
    counter = Decimal("135.00") if status == OfferStatus.countered else None
    offer = await h.offer(item, buyer, status=status.value, counter_amount=counter)

    body: dict[str, object] = {"action": action}
    if action == "counter":
        body["counter_amount"] = "125.50"
    resp = await client.post(
        f"/api/v1/offers/{offer.id}/actions", json=body, headers=people[actor].headers
    )

    want_status, want_to = expected(status, action, actor)
    assert resp.status_code == want_status, resp.text
    if want_status == 409:
        assert h.code(resp) == "invalid_transition"
    if want_status == 403:
        assert h.code(resp) == "not_your_action"
    stored = await h.fetch(Offer, offer.id)
    if want_to is None:
        assert stored.status == status.value  # nothing changed
    else:
        assert stored.status == want_to
        assert resp.json()["status"] == want_to


async def test_table_matches_spec() -> None:
    s = OfferStatus
    assert {(k[0].value, k[1]): (v.actor.value, v.to.value) for k, v in TRANSITIONS.items()} == {
        (s.pending, "accept"): ("seller", "accepted"),
        (s.pending, "reject"): ("seller", "rejected"),
        (s.pending, "counter"): ("seller", "countered"),
        (s.pending, "withdraw"): ("buyer", "withdrawn"),
        (s.countered, "accept"): ("buyer", "accepted"),
        (s.countered, "reject"): ("buyer", "rejected"),
        (s.countered, "withdraw_counter"): ("seller", "pending"),
    }
    assert {t.actor for t in TRANSITIONS.values()} == {Party.buyer, Party.seller}


# --- effects of specific transitions -----------------------------------------------------------


async def test_accept_creates_order_with_commission(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    item = await h.listing(seller, quantity=3, quantity_available=3)
    offer = await h.offer(item, buyer, quantity=1, amount=Decimal("85.10"))

    resp = await client.post(f"/api/v1/offers/{offer.id}/actions", json={"action": "accept"},
                             headers=seller.headers)  # fmt: skip
    assert resp.status_code == 200, resp.text
    order_id = resp.json()["order_id"]
    order = await h.fetch(Order, order_id)
    assert order.amount == Decimal("85.10")
    assert order.commission_amount == Decimal("4.26")  # ROUND_HALF_UP of 4.255
    assert order.seller_payout == Decimal("80.84")
    assert order.commission_rate == Decimal("0.050")
    assert order.status == "created"
    assert order.listing_title == item.title  # snapshot
    assert order.order_number.startswith("XM-")

    listing = await h.fetch(Listing, item.id)
    assert listing.quantity_available == 2
    assert listing.status == "published"

    async with get_sessionmaker()() as db:
        events = list(await db.scalars(select(OrderEvent).where(OrderEvent.order_id == order.id)))
        assert [(e.from_status, e.to_status) for e in events] == [(None, "created")]
        actions = list(await db.scalars(
            select(OfferEvent.action).where(OfferEvent.offer_id == offer.id)
        ))  # fmt: skip
        assert actions == ["accept"]


async def test_buyer_accepting_counter_uses_counter_amount(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    item = await h.listing(seller)
    offer = await h.offer(item, buyer, status="countered", counter_amount=Decimal("0.50"),
                          quantity=1)  # fmt: skip
    resp = await client.post(f"/api/v1/offers/{offer.id}/actions", json={"action": "accept"},
                             headers=buyer.headers)  # fmt: skip
    assert resp.status_code == 200
    order = await h.fetch(Order, resp.json()["order_id"])
    assert (order.amount, order.commission_amount) == (Decimal("0.50"), Decimal("0.03"))


async def test_accept_of_last_units_reserves_listing_and_expires_other_offers(
    client: httpx.AsyncClient,
) -> None:
    seller, a, b = await h.member(), await h.member(), await h.member()
    item = await h.listing(seller, quantity=2, quantity_available=2)
    winner = await h.offer(item, a, quantity=2)
    other = await h.offer(item, b, quantity=1)

    resp = await client.post(f"/api/v1/offers/{winner.id}/actions", json={"action": "accept"},
                             headers=seller.headers)  # fmt: skip
    assert resp.status_code == 200

    listing = await h.fetch(Listing, item.id)
    assert (listing.quantity_available, listing.status) == (0, "reserved")
    assert (await h.fetch(Offer, other.id)).status == "expired"


async def test_accept_when_stock_ran_out_expires_offer_and_409s(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    item = await h.listing(seller, quantity=5, quantity_available=1)
    offer = await h.offer(item, buyer, quantity=2)

    resp = await client.post(f"/api/v1/offers/{offer.id}/actions", json={"action": "accept"},
                             headers=seller.headers)  # fmt: skip
    assert resp.status_code == 409
    assert h.code(resp) == "listing_unavailable"
    assert (await h.fetch(Offer, offer.id)).status == "expired"  # kept despite the error
    async with get_sessionmaker()() as db:
        assert await db.scalar(select(func.count()).select_from(Order)) == 0


async def test_counter_requires_amount_and_validates_it(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    offer = await h.offer(await h.listing(seller), buyer)
    url = f"/api/v1/offers/{offer.id}/actions"
    missing = await client.post(url, json={"action": "counter"}, headers=seller.headers)
    assert (missing.status_code, h.code(missing)) == (422, "counter_amount_required")
    for bad in ("0", "-5", "1000000000.01", "10.555"):
        resp = await client.post(url, json={"action": "counter", "counter_amount": bad},
                                 headers=seller.headers)  # fmt: skip
        assert resp.status_code == 422, bad


async def test_withdraw_counter_restores_original_amount(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    offer = await h.offer(await h.listing(seller), buyer, status="countered",
                          counter_amount=Decimal("140.00"))  # fmt: skip
    url = f"/api/v1/offers/{offer.id}/actions"
    resp = await client.post(url, json={"action": "withdraw_counter"}, headers=seller.headers)
    assert resp.status_code == 200
    body = resp.json()
    assert (body["status"], body["counter_amount"], body["amount"]) == ("pending", None, "130.00")


async def test_allowed_actions_follow_the_table(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    offer = await h.offer(await h.listing(seller), buyer)
    as_seller = await client.get(f"/api/v1/offers/{offer.id}", headers=seller.headers)
    as_buyer = await client.get(f"/api/v1/offers/{offer.id}", headers=buyer.headers)
    assert as_seller.json()["allowed_actions"] == ["accept", "reject", "counter"]
    assert as_buyer.json()["allowed_actions"] == ["withdraw"]
