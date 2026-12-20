"""Every allowed and forbidden order transition (SPEC §5), over HTTP, for every actor."""

from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select

from app.core.db import get_sessionmaker
from app.models import DeliveryRequest, Listing, Order, OrderEvent, Review
from app.models.enums import OrderStatus
from app.services.orders import TRANSITIONS, Role
from tests import api_helpers as h

pytestmark = pytest.mark.usefixtures("clean_db")

ACTIONS = ["pay_demo", "mark_collected", "mark_in_transit", "mark_delivered", "confirm_receipt",
           "complete_with_review", "cancel", "dispute"]  # fmt: skip
ACTORS = ["buyer", "seller", "admin", "outsider"]


def expected(status: OrderStatus, action: str, actor: str) -> tuple[int, str | None]:
    if actor == "outsider":
        return 404, None
    transition = TRANSITIONS.get((status, action))
    if transition is None:
        return 409, None
    if Role(actor) not in transition.roles:
        return 403, None
    return 200, transition.to.value


@pytest.mark.parametrize("actor", ACTORS)
@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("status", list(OrderStatus))
async def test_transition_matrix(
    client: httpx.AsyncClient, status: OrderStatus, action: str, actor: str
) -> None:
    seller, buyer = await h.member(), await h.member()
    people = {"seller": seller, "buyer": buyer, "admin": await h.member("admin"),
              "outsider": await h.member()}  # fmt: skip
    order = await h.order(await h.listing(seller), buyer, status=status.value)

    resp = await client.post(f"/api/v1/orders/{order.id}/actions", json={"action": action},
                             headers=people[actor].headers)  # fmt: skip

    want_status, want_to = expected(status, action, actor)
    assert resp.status_code == want_status, resp.text
    if want_status == 409:
        assert h.code(resp) == "invalid_transition"
    if want_status == 403:
        assert h.code(resp) == "not_your_action"
    stored = await h.fetch(Order, order.id)
    assert stored.status == (want_to or status.value)


async def test_table_matches_spec() -> None:
    s = OrderStatus
    table = {(k[0].value, k[1]): (sorted(r.value for r in v.roles), v.to.value)
             for k, v in TRANSITIONS.items()}  # fmt: skip
    disputable = ["payment_confirmed", "transport_requested", "collected", "in_transit",
                  "delivered", "received"]  # fmt: skip
    assert table == {
        (s.created, "pay_demo"): (["buyer"], "payment_confirmed"),
        (s.payment_confirmed, "mark_collected"): (["seller"], "collected"),
        (s.transport_requested, "mark_collected"): (["seller"], "collected"),
        (s.collected, "mark_in_transit"): (["seller"], "in_transit"),
        (s.in_transit, "mark_delivered"): (["seller"], "delivered"),
        (s.delivered, "confirm_receipt"): (["buyer"], "received"),
        (s.received, "complete_with_review"): (["buyer"], "completed"),
        (s.created, "cancel"): (["admin", "buyer", "seller"], "cancelled"),
        **{(st, "dispute"): (["buyer", "seller"], "disputed") for st in disputable},
    }


# --- effects ------------------------------------------------------------------------------------


async def test_pay_demo_records_two_events_and_simulated_payment(
    client: httpx.AsyncClient,
) -> None:
    seller, buyer = await h.member(), await h.member()
    order = await h.order(await h.listing(seller), buyer)
    resp = await client.post(f"/api/v1/orders/{order.id}/actions", json={"action": "pay_demo"},
                             headers=buyer.headers)  # fmt: skip
    assert resp.status_code == 200
    body = resp.json()
    assert (body["payment_status"], body["payment_method"], body["payment_provider"]) == (
        "simulated_paid", "demo", "sandbox",
    )  # fmt: skip
    async with get_sessionmaker()() as db:
        events = list(await db.scalars(
            select(OrderEvent).where(OrderEvent.order_id == order.id)
            .order_by(OrderEvent.seq)
        ))  # fmt: skip
    steps = [(e.from_status, e.to_status, e.actor_id) for e in events]
    assert steps == [
        ("created", "payment_initiated", buyer.id),
        ("payment_initiated", "payment_confirmed", None),  # system
    ]


@pytest.mark.parametrize("actor", ["buyer", "seller", "admin"])
async def test_cancel_returns_stock_and_republishes(client: httpx.AsyncClient, actor: str) -> None:
    seller, buyer = await h.member(), await h.member()
    people = {"buyer": buyer, "seller": seller, "admin": await h.member("admin")}
    item = await h.listing(seller, quantity=2, quantity_available=2)
    order = await h.order(item, buyer, qty=2)
    await h.set_fields(Listing, item.id, status="reserved")

    resp = await client.post(f"/api/v1/orders/{order.id}/actions", json={"action": "cancel"},
                             headers=people[actor].headers)  # fmt: skip
    assert resp.status_code == 200
    listing = await h.fetch(Listing, item.id)
    assert (listing.quantity_available, listing.status) == (2, "published")


async def test_complete_with_review_creates_review_and_marks_sold(
    client: httpx.AsyncClient,
) -> None:
    seller, buyer = await h.member(), await h.member()
    item = await h.listing(seller, quantity=1, quantity_available=1)
    order = await h.order(item, buyer, status="received", qty=1)
    await h.set_fields(Listing, item.id, status="reserved")

    review = {"rating": 4, "accuracy": 5, "comment": "Xoolo fiican"}
    resp = await client.post(f"/api/v1/orders/{order.id}/actions",
                             json={"action": "complete_with_review", "review": review},
                             headers=buyer.headers)  # fmt: skip
    assert resp.status_code == 200, resp.text
    assert resp.json()["reviewed"] is True
    async with get_sessionmaker()() as db:
        saved = await db.scalar(select(Review).where(Review.order_id == order.id))
    assert saved is not None
    assert (saved.rating, saved.reviewer_id, saved.reviewee_id) == (4, buyer.id, seller.id)
    assert (await h.fetch(Listing, item.id)).status == "sold"


async def test_complete_without_review_is_allowed(client: httpx.AsyncClient) -> None:
    """PLAN S1: the review is optional, so an order can't get stuck at `received`."""
    seller, buyer = await h.member(), await h.member()
    order = await h.order(await h.listing(seller), buyer, status="received")
    url = f"/api/v1/orders/{order.id}/actions"
    resp = await client.post(url, json={"action": "complete_with_review"}, headers=buyer.headers)
    assert resp.status_code == 200
    assert resp.json()["reviewed"] is False


async def test_review_only_with_completion(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    order = await h.order(await h.listing(seller), buyer, status="delivered")
    resp = await client.post(f"/api/v1/orders/{order.id}/actions",
                             json={"action": "confirm_receipt", "review": {"rating": 5}},
                             headers=buyer.headers)  # fmt: skip
    assert (resp.status_code, h.code(resp)) == (422, "review_not_allowed")


@pytest.mark.parametrize("status", ["payment_confirmed", "transport_requested"])
async def test_seller_transport_steps_blocked_while_delivery_active(
    client: httpx.AsyncClient, status: str
) -> None:
    """PLAN C2: with an active delivery request, only the transporter moves the order."""
    seller, buyer = await h.member(), await h.member()
    item = await h.listing(seller)
    order = await h.order(item, buyer, status=status)
    async with get_sessionmaker()() as db:
        db.add(DeliveryRequest(order_id=order.id, pickup_area="Burao", pickup_region="togdheer",
                               destination="Hargeisa", currency="USD"))  # fmt: skip
        await db.commit()

    detail = await client.get(f"/api/v1/orders/{order.id}", headers=seller.headers)
    assert "mark_collected" not in detail.json()["allowed_actions"]
    resp = await client.post(f"/api/v1/orders/{order.id}/actions",
                             json={"action": "mark_collected"}, headers=seller.headers)  # fmt: skip
    assert (resp.status_code, h.code(resp)) == (409, "delivery_active")


async def test_order_shows_server_computed_money(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    order = await h.order(await h.listing(seller, price=Decimal("85.10")), buyer)
    body = (await client.get(f"/api/v1/orders/{order.id}", headers=buyer.headers)).json()
    assert (body["amount"], body["commission_amount"], body["seller_payout"]) == (
        "85.10", "4.26", "80.84",
    )  # fmt: skip
    assert body["allowed_actions"] == ["pay_demo", "cancel"]
