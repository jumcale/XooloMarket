"""Delivery-request state machine (SPEC §5) with its order side effects, the transporter contact
window (PLAN Q3), open-job visibility, disputes freezing transport (S7) and own-order rules (S9)."""

from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select

from app.core.db import get_sessionmaker
from app.models import DeliveryRequest, Order, OrderEvent, TransporterProfile
from app.models.enums import DeliveryStatus
from app.services.transport import TRANSITIONS, DRole
from tests import api_helpers as h

pytestmark = pytest.mark.usefixtures("clean_db")

ACTIONS = [
    "quote",
    "accept_quote",
    "schedule_pickup",
    "mark_picked_up",
    "mark_in_transit",
    "mark_delivered",
    "confirm",
    "cancel",
]
ACTORS = ["buyer", "seller", "transporter", "admin", "outsider"]
# The order status that goes with each delivery status when the data is consistent.
ORDER_FOR = {
    "requested": "transport_requested",
    "quoted": "transport_requested",
    "accepted": "transport_requested",
    "pickup_scheduled": "transport_requested",
    "picked_up": "collected",
    "in_transit": "in_transit",
    "delivered": "delivered",
    "confirmed": "received",
    "cancelled": "payment_confirmed",
}


def expected(status: DeliveryStatus, action: str, actor: str) -> tuple[int, str | None]:
    if actor == "outsider":
        return 404, None
    transition = TRANSITIONS.get((status, action))
    if transition is None:
        return 409, None
    if DRole(actor) not in transition.roles:
        return 403, None
    return 200, transition.to.value


def body(action: str) -> dict[str, object]:
    return {"action": action, "quote_price": "70.00"} if action == "quote" else {"action": action}


@pytest.mark.parametrize("actor", ACTORS)
@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("status", list(DeliveryStatus))
async def test_transition_matrix(
    client: httpx.AsyncClient, status: DeliveryStatus, action: str, actor: str
) -> None:
    seller, buyer = await h.member(), await h.member()
    driver, profile = await h.transporter()
    people = {
        "seller": seller,
        "buyer": buyer,
        "transporter": driver,
        "admin": await h.member("admin"),
        "outsider": await h.member(),
    }
    order = await h.order(await h.listing(seller), buyer, status=ORDER_FOR[status.value])
    request = await h.delivery(order, profile, status.value)

    resp = await client.post(
        f"/api/v1/delivery-requests/{request.id}/actions",
        json=body(action),
        headers=people[actor].headers,
    )

    want, to = expected(status, action, actor)
    assert resp.status_code == want, resp.text
    stored = await h.fetch(DeliveryRequest, request.id)
    assert stored.status == (to or status.value)
    if to is not None:
        transition = TRANSITIONS[(status, action)]
        stored_order = await h.fetch(Order, order.id)
        assert stored_order.status == (
            transition.order_to.value if transition.order_to else ORDER_FOR[status.value]
        )


async def test_full_journey_moves_the_order(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    driver, profile = await h.transporter()
    item = await h.listing(seller)
    order = await h.order(item, buyer, status="payment_confirmed")

    created = await client.post(
        f"/api/v1/orders/{order.id}/delivery-requests",
        json={"destination": "Hargeisa, Jigjiga Yar"},
        headers=buyer.headers,
    )
    assert created.status_code == 201, created.text
    rid = created.json()["id"]
    assert created.json()["pickup_region"] == "togdheer"  # defaulted from the listing
    assert (await h.fetch(Order, order.id)).status == "transport_requested"

    url = f"/api/v1/delivery-requests/{rid}/actions"
    steps = [
        (driver, {"action": "quote", "quote_price": "65.00"}, "quoted", "transport_requested"),
        (buyer, {"action": "accept_quote"}, "accepted", "transport_requested"),
        (driver, {"action": "schedule_pickup"}, "pickup_scheduled", "transport_requested"),
        (driver, {"action": "mark_picked_up"}, "picked_up", "collected"),
        (driver, {"action": "mark_in_transit"}, "in_transit", "in_transit"),
        (driver, {"action": "mark_delivered"}, "delivered", "delivered"),
        (buyer, {"action": "confirm"}, "confirmed", "received"),
    ]
    for who, payload, d_status, o_status in steps:
        resp = await client.post(url, json=payload, headers=who.headers)
        assert resp.status_code == 200, (payload, resp.text)
        assert resp.json()["status"] == d_status
        assert (await h.fetch(Order, order.id)).status == o_status

    assert (await h.fetch(TransporterProfile, profile.id)).completed_jobs == 1
    async with get_sessionmaker()() as db:
        trail = list(
            await db.scalars(
                select(OrderEvent.to_status)
                .where(OrderEvent.order_id == order.id)
                .order_by(OrderEvent.seq)
            )
        )
    assert trail == ["transport_requested", "collected", "in_transit", "delivered", "received"]

    # The buyer then completes with a review; its delivery score becomes the transporter rating.
    done = await client.post(
        f"/api/v1/orders/{order.id}/actions",
        json={"action": "complete_with_review", "review": {"rating": 5, "delivery": 4}},
        headers=buyer.headers,
    )
    assert done.status_code == 200
    assert (await h.fetch(TransporterProfile, profile.id)).rating == Decimal("4.00")


async def test_open_requests_and_quoting_claims_the_job(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    verified, profile = await h.transporter(areas=("togdheer", "saaxil"))
    unverified, _ = await h.transporter(verified=False)
    elsewhere, _ = await h.transporter(areas=("awdal",))
    order = await h.order(await h.listing(seller), buyer, status="transport_requested")
    request = await h.delivery(order, None)

    listed = await client.get("/api/v1/delivery-requests/open", headers=verified.headers)
    assert [r["id"] for r in listed.json()] == [str(request.id)]
    assert "buyer" not in listed.text and "252" not in listed.text  # no names or phones
    assert (
        await client.get("/api/v1/delivery-requests/open", headers=elsewhere.headers)
    ).json() == []
    resp = await client.get("/api/v1/delivery-requests/open", headers=unverified.headers)
    assert (resp.status_code, h.code(resp)) == (403, "not_verified_transporter")

    # Outside the region or unverified: can't even see it.
    for outsider in (unverified, elsewhere):
        resp = await client.get(f"/api/v1/delivery-requests/{request.id}", headers=outsider.headers)
        assert resp.status_code == 404

    quote = await client.post(
        f"/api/v1/delivery-requests/{request.id}/actions",
        json={"action": "quote", "quote_price": "80.00"},
        headers=verified.headers,
    )
    assert quote.status_code == 200
    assert quote.json()["transporter"]["id"] == str(profile.id)
    assert quote.json()["my_role"] == "transporter"
    other, _ = await h.transporter()
    resp = await client.get(f"/api/v1/delivery-requests/{request.id}", headers=other.headers)
    assert resp.status_code == 404  # taken: no longer open to other transporters


async def test_contact_window_for_assigned_transporter(client: httpx.AsyncClient) -> None:
    """PLAN Q3: contact readable from accepted through in_transit, and not before or after."""
    seller, buyer = await h.member(), await h.member(phone="252634777888")
    driver, profile = await h.transporter()
    item = await h.listing(seller)
    order = await h.order(item, buyer, status="transport_requested")
    request = await h.delivery(order, profile, "quoted")
    contact_url = f"/api/v1/listings/{item.id}/contact"

    async def can_read() -> bool:
        return (await client.get(contact_url, headers=driver.headers)).status_code == 200

    async def detail_contact() -> object:
        detail = await client.get(f"/api/v1/delivery-requests/{request.id}", headers=driver.headers)
        return detail.json()["pickup_contact"]

    assert not await can_read() and await detail_contact() is None  # quoted: not yet
    for status, order_status in (
        ("accepted", "transport_requested"),
        ("pickup_scheduled", "transport_requested"),
        ("picked_up", "collected"),
        ("in_transit", "in_transit"),
    ):
        await h.set_fields(DeliveryRequest, request.id, status=status)
        await h.set_fields(Order, order.id, status=order_status)
        assert await can_read(), status
        assert await detail_contact() == {
            "seller_phone": "252634112233",
            "exact_location": "Plot 7",
            "buyer_phone": "252634777888",
        }
    for status in ("delivered", "confirmed", "cancelled"):
        await h.set_fields(DeliveryRequest, request.id, status=status)
        assert not await can_read(), status
        assert await detail_contact() is None

    # Another transporter, or the same one on a different listing, never gets in.
    other, _ = await h.transporter()
    await h.set_fields(DeliveryRequest, request.id, status="in_transit")
    assert (await client.get(contact_url, headers=other.headers)).status_code == 403
    unrelated = await h.listing(seller)
    resp = await client.get(f"/api/v1/listings/{unrelated.id}/contact", headers=driver.headers)
    assert resp.status_code == 403


async def test_dispute_freezes_delivery(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    driver, profile = await h.transporter()
    order = await h.order(await h.listing(seller), buyer, status="collected")
    request = await h.delivery(order, profile, "picked_up")
    dispute = await client.post(
        f"/api/v1/orders/{order.id}/actions", json={"action": "dispute"}, headers=buyer.headers
    )
    assert dispute.status_code == 200
    resp = await client.post(
        f"/api/v1/delivery-requests/{request.id}/actions",
        json={"action": "mark_in_transit"},
        headers=driver.headers,
    )
    assert (resp.status_code, h.code(resp)) == (409, "order_disputed")
    detail = await client.get(f"/api/v1/delivery-requests/{request.id}", headers=driver.headers)
    assert detail.json()["allowed_actions"] == []


async def test_party_cannot_transport_own_order(client: httpx.AsyncClient) -> None:
    """PLAN S9."""
    seller_driver, profile = await h.transporter()
    buyer = await h.member()
    order = await h.order(await h.listing(seller_driver), buyer, status="payment_confirmed")
    resp = await client.post(
        f"/api/v1/orders/{order.id}/delivery-requests",
        json={"destination": "Hargeisa", "transporter_profile_id": str(profile.id)},
        headers=buyer.headers,
    )
    assert (resp.status_code, h.code(resp)) == (422, "own_order")

    open_req = await client.post(
        f"/api/v1/orders/{order.id}/delivery-requests",
        json={"destination": "Hargeisa"},
        headers=buyer.headers,
    )
    assert open_req.status_code == 201
    listed = await client.get("/api/v1/delivery-requests/open", headers=seller_driver.headers)
    assert listed.json() == []  # their own sale isn't offered to them


@pytest.mark.parametrize(
    ("order_status", "who", "status", "code"),
    [
        ("created", "buyer", 409, "order_not_ready"),
        ("transport_requested", "buyer", 409, "order_not_ready"),
        ("payment_confirmed", "seller", 403, "not_order_buyer"),
        ("payment_confirmed", "outsider", 404, None),
    ],
)
async def test_create_rules(
    client: httpx.AsyncClient, order_status: str, who: str, status: int, code: str | None
) -> None:
    seller, buyer, outsider = await h.member(), await h.member(), await h.member()
    order = await h.order(await h.listing(seller), buyer, status=order_status)
    people = {"buyer": buyer, "seller": seller, "outsider": outsider}
    resp = await client.post(
        f"/api/v1/orders/{order.id}/delivery-requests",
        json={"destination": "Hargeisa"},
        headers=people[who].headers,
    )
    assert resp.status_code == status
    if code:
        assert h.code(resp) == code


async def test_quote_needs_price_and_others_cannot_send_one(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    driver, profile = await h.transporter()
    order = await h.order(await h.listing(seller), buyer, status="transport_requested")
    request = await h.delivery(order, profile, "requested")
    url = f"/api/v1/delivery-requests/{request.id}/actions"
    missing = await client.post(url, json={"action": "quote"}, headers=driver.headers)
    assert (missing.status_code, h.code(missing)) == (422, "quote_price_required")
    await client.post(url, json={"action": "quote", "quote_price": "50"}, headers=driver.headers)
    sneaky = await client.post(
        url, json={"action": "accept_quote", "quote_price": "1"}, headers=buyer.headers
    )
    assert (sneaky.status_code, h.code(sneaky)) == (422, "quote_price_not_allowed")


async def test_cancel_returns_order_to_paid_and_allows_a_new_request(
    client: httpx.AsyncClient,
) -> None:
    seller, buyer = await h.member(), await h.member()
    order = await h.order(await h.listing(seller), buyer, status="payment_confirmed")
    first = await client.post(
        f"/api/v1/orders/{order.id}/delivery-requests",
        json={"destination": "Hargeisa"},
        headers=buyer.headers,
    )
    cancel = await client.post(
        f"/api/v1/delivery-requests/{first.json()['id']}/actions",
        json={"action": "cancel"},
        headers=buyer.headers,
    )
    assert cancel.status_code == 200
    assert (await h.fetch(Order, order.id)).status == "payment_confirmed"
    again = await client.post(
        f"/api/v1/orders/{order.id}/delivery-requests",
        json={"destination": "Berbera"},
        headers=buyer.headers,
    )
    assert again.status_code == 201


async def test_transporter_profiles(client: httpx.AsyncClient) -> None:
    user = await h.member()
    profile = {
        "business_name": "Geeddi Express",
        "owner_name": "Cabdi Nuur",
        "phone": "+252 63 400 1111",
        "service_areas": ["togdheer", "togdheer", "sool"],
        "base_rate": "30.00",
        "rate_per_km": "1.10",
    }
    resp = await client.put("/api/v1/me/transporter-profile", json=profile, headers=user.headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert (data["phone"], data["service_areas"], data["verified"]) == (
        "252634001111",
        ["sool", "togdheer"],
        False,
    )
    forged = await client.put(
        "/api/v1/me/transporter-profile", json=profile | {"verified": True}, headers=user.headers
    )
    assert forged.status_code == 422  # verification is admin-only

    listed = await client.get("/api/v1/transporters", params={"region": "sool"})
    assert [t["business_name"] for t in listed.json()] == ["Geeddi Express"]
    assert (await client.get("/api/v1/transporters", params={"region": "awdal"})).json() == []
