"""SPEC §4 / CLAUDE.md rule 5: the seller's phone and exact location are returned only by
GET /listings/{id}/contact, and only to the owner, an admin, or a buyer whose order on that
listing is paid and not cancelled (PLAN S2)."""

import httpx
import pytest

from app.models import Order
from tests import api_helpers as h

pytestmark = pytest.mark.usefixtures("clean_db")


def url(listing_id: object) -> str:
    return f"/api/v1/listings/{listing_id}/contact"


async def test_guest_must_sign_in(client: httpx.AsyncClient) -> None:
    item = await h.listing(await h.member())
    resp = await client.get(url(item.id))
    assert resp.status_code == 401


async def test_owner_and_admin_can_read(client: httpx.AsyncClient) -> None:
    seller, admin = await h.member(), await h.member("admin")
    item = await h.listing(seller)
    for who in (seller, admin):
        resp = await client.get(url(item.id), headers=who.headers)
        assert resp.status_code == 200
        assert resp.json() == {
            "phone": "252634112233",
            "exact_location": "Plot 7",
            "whatsapp_url": "https://wa.me/252634112233",
        }


async def test_other_user_is_locked_out(client: httpx.AsyncClient) -> None:
    item = await h.listing(await h.member())
    resp = await client.get(url(item.id), headers=(await h.member()).headers)
    assert (resp.status_code, h.code(resp)) == (403, "contact_locked")


async def test_unlocks_only_after_payment_and_relocks_when_cancelled(
    client: httpx.AsyncClient,
) -> None:
    seller, buyer = await h.member(), await h.member()
    item = await h.listing(seller)
    order = await h.order(item, buyer, status="created")

    assert (await client.get(url(item.id), headers=buyer.headers)).status_code == 403

    paid = await client.post(f"/api/v1/orders/{order.id}/actions", json={"action": "pay_demo"},
                             headers=buyer.headers)  # fmt: skip
    assert paid.status_code == 200
    unlocked = await client.get(url(item.id), headers=buyer.headers)
    assert unlocked.status_code == 200
    assert unlocked.json()["phone"] == "252634112233"

    # e.g. an admin resolves a dispute as cancelled (Prompt 5): access goes away again.
    await h.set_fields(Order, order.id, status="cancelled")
    assert (await client.get(url(item.id), headers=buyer.headers)).status_code == 403


async def test_another_buyers_order_does_not_unlock(client: httpx.AsyncClient) -> None:
    seller, buyer, other = await h.member(), await h.member(), await h.member()
    item = await h.listing(seller)
    await h.order(item, buyer, status="payment_confirmed")
    assert (await client.get(url(item.id), headers=other.headers)).status_code == 403


async def test_order_on_a_different_listing_does_not_unlock(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    bought = await h.listing(seller)
    other_listing = await h.listing(seller)
    await h.order(bought, buyer, status="completed")
    assert (await client.get(url(other_listing.id), headers=buyer.headers)).status_code == 403


async def test_private_listing_contact_is_404_for_outsiders(client: httpx.AsyncClient) -> None:
    item = await h.listing(await h.member(), status="draft")
    resp = await client.get(url(item.id), headers=(await h.member()).headers)
    assert resp.status_code == 404


async def test_contact_never_appears_in_listing_responses(client: httpx.AsyncClient) -> None:
    seller = await h.member()
    item = await h.listing(seller)
    for path in (f"/api/v1/listings/{item.id}", "/api/v1/listings", "/api/v1/listings/featured"):
        for headers in ({}, seller.headers):
            resp = await client.get(path, headers=headers)
            assert "252634112233" not in resp.text
            assert "Plot 7" not in resp.text
