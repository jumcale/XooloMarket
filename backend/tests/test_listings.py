"""Listing endpoints: create, browse, detail visibility, edit rules, owner status actions, views,
favorites."""

import io
from decimal import Decimal
from typing import Any

import httpx
import pytest
from PIL import Image
from sqlalchemy import func, select

from app.core.db import get_sessionmaker
from app.models import Listing, ListingPriceHistory, Offer, SellerContact
from tests import api_helpers as h

pytestmark = pytest.mark.usefixtures("clean_db")


def new_listing(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "seller_type": "pastoralist",
        "title": "Hasha geela Burco",
        "species": "camel",
        "breed": "Siifdaar",
        "sex": "female",
        "age_years": "5.5",
        "weight_kg": "420",
        "purpose": "milk",
        "quantity": 3,
        "description": "Hasha caano badan",
        "price": "950.00",
        "currency": "USD",
        "price_type": "negotiable",
        "region": "togdheer",
        "district": "burao",
        "public_location": "Burao livestock market",
        "contact_phone": "063 411 2233",
        "exact_location": "Behind the water point",
        "publish": True,
    }
    return body | overrides


async def upload(client: httpx.AsyncClient, who: h.Member) -> str:
    out = io.BytesIO()
    Image.new("RGB", (800, 600), (1, 2, 3)).save(out, "JPEG")
    resp = await client.post("/api/v1/uploads/images", headers=who.headers,
                             files={"file": ("a.jpg", out.getvalue(), "image/jpeg")})  # fmt: skip
    return str(resp.json()["storage_key"])


# --- create -------------------------------------------------------------------------------------


async def test_create_listing(client: httpx.AsyncClient) -> None:
    seller = await h.member()
    key = await upload(client, seller)
    resp = await client.post("/api/v1/listings", json=new_listing(photo_keys=[key]),
                             headers=seller.headers)  # fmt: skip
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["marketplace_id"].startswith("XLM-CAMEL-")
    assert body["status"] == "published"
    assert body["quantity_available"] == 3
    assert body["seller"]["id"] == str(seller.id)
    assert body["is_owner"] is True
    assert body["photos"][0]["storage_key"] == key
    assert (body["photos"][0]["width"], body["photos"][0]["height"]) == (800, 600)
    assert [p["price"] for p in body["price_history"]] == ["950.00"]
    assert "252634112233" not in resp.text  # contact stays private

    async with get_sessionmaker()() as db:
        contact = await db.scalar(select(SellerContact))
    assert contact is not None and contact.phone == "252634112233"  # local number, stored with 252


async def test_create_defaults_to_draft_and_ignores_server_fields(
    client: httpx.AsyncClient,
) -> None:
    seller = await h.member()
    body = new_listing()
    del body["publish"]
    resp = await client.post("/api/v1/listings", json=body, headers=seller.headers)
    assert resp.json()["status"] == "draft"
    for forbidden in ({"status": "published"}, {"featured": True}, {"seller_id": str(seller.id)},
                      {"veterinarian_verified": True}, {"quantity_available": 99}):  # fmt: skip
        resp = await client.post("/api/v1/listings", json=new_listing(**forbidden),
                                 headers=seller.headers)  # fmt: skip
        assert resp.status_code == 422, forbidden  # extra fields are rejected outright


@pytest.mark.parametrize(
    ("override", "code"),
    [
        ({"district": "hargeisa"}, "invalid_district"),
        ({"price": "0"}, "validation_error"),
        ({"price": "12.345"}, "validation_error"),
        ({"description": "x" * 3001}, "validation_error"),
        ({"video_url": "http://example.com/v"}, "validation_error"),
        ({"contact_phone": "12"}, "validation_error"),
        ({"photo_keys": ["k"] * 9}, "validation_error"),
    ],
)
async def test_create_validation(
    client: httpx.AsyncClient, override: dict[str, Any], code: str
) -> None:
    resp = await client.post("/api/v1/listings", json=new_listing(**override),
                             headers=(await h.member()).headers)  # fmt: skip
    assert resp.status_code == 422, resp.text
    assert h.code(resp) == code


async def test_cannot_attach_someone_elses_upload(client: httpx.AsyncClient) -> None:
    owner, thief = await h.member(), await h.member()
    key = await upload(client, owner)
    resp = await client.post("/api/v1/listings", json=new_listing(photo_keys=[key]),
                             headers=thief.headers)  # fmt: skip
    assert (resp.status_code, h.code(resp)) == (422, "photo_not_owned")


async def test_guest_cannot_create(client: httpx.AsyncClient) -> None:
    assert (await client.post("/api/v1/listings", json=new_listing())).status_code == 401


# --- browse & detail ----------------------------------------------------------------------------


async def test_browse_filters_and_visibility(client: httpx.AsyncClient) -> None:
    seller = await h.member()
    camel = await h.listing(seller, species="camel", title="Geel caano", breed="Siifdaar",
                            price=Decimal("900"), region="sanaag", district="erigavo",
                            veterinarian_verified=True)  # fmt: skip
    goat = await h.listing(seller, price=Decimal("70"))
    reserved = await h.listing(seller, status="reserved", quantity_available=0)
    for hidden in ("draft", "sold", "suspended", "expired"):
        await h.listing(seller, status=hidden)

    async def ids(**params: Any) -> set[str]:
        resp = await client.get("/api/v1/listings", params=params)
        assert resp.status_code == 200
        return {item["id"] for item in resp.json()["items"]}

    assert await ids() == {str(camel.id), str(goat.id), str(reserved.id)}
    assert await ids(species="camel") == {str(camel.id)}
    assert await ids(region="sanaag") == {str(camel.id)}
    assert await ids(q="siifdaar") == {str(camel.id)}
    assert await ids(max_price="100") == {str(goat.id), str(reserved.id)}
    assert await ids(verified_only="true") == {str(camel.id)}

    page = (await client.get("/api/v1/listings", params={"sort": "price_desc", "limit": 1})).json()
    assert (page["total"], page["limit"], page["items"][0]["id"]) == (3, 1, str(camel.id))
    assert (await client.get("/api/v1/listings", params={"limit": 51})).status_code == 422


async def test_private_listing_detail(client: httpx.AsyncClient) -> None:
    seller, other, admin = await h.member(), await h.member(), await h.member("admin")
    draft = await h.listing(seller, status="draft")
    path = f"/api/v1/listings/{draft.id}"
    assert (await client.get(path)).status_code == 404
    assert (await client.get(path, headers=other.headers)).status_code == 404
    assert (await client.get(path, headers=seller.headers)).status_code == 200
    assert (await client.get(path, headers=admin.headers)).status_code == 200


# --- edit ----------------------------------------------------------------------------------------


async def test_edit_price_records_history(client: httpx.AsyncClient) -> None:
    seller = await h.member()
    item = await h.listing(seller)
    resp = await client.patch(f"/api/v1/listings/{item.id}", json={"price": "65.00"},
                              headers=seller.headers)  # fmt: skip
    assert resp.status_code == 200
    assert [p["price"] for p in resp.json()["price_history"]] == ["65.00"]
    async with get_sessionmaker()() as db:
        assert await db.scalar(select(func.count()).select_from(ListingPriceHistory)) == 1


async def test_edit_permissions(client: httpx.AsyncClient) -> None:
    seller, other, admin = await h.member(), await h.member(), await h.member("admin")
    item = await h.listing(seller)
    draft = await h.listing(seller, status="draft")
    patch = {"title": "Ri cusub"}
    resp = await client.patch(f"/api/v1/listings/{item.id}", json=patch, headers=other.headers)
    assert (resp.status_code, h.code(resp)) == (403, "listing_not_editable")
    resp = await client.patch(f"/api/v1/listings/{draft.id}", json=patch, headers=other.headers)
    assert resp.status_code == 404
    resp = await client.patch(f"/api/v1/listings/{item.id}", json=patch, headers=admin.headers)
    assert resp.status_code == 200
    resp = await client.patch(f"/api/v1/listings/{item.id}", json=patch)
    assert resp.status_code == 401


@pytest.mark.parametrize("status", ["suspended", "rejected", "sold"])
async def test_owner_cannot_edit_locked(client: httpx.AsyncClient, status: str) -> None:
    seller = await h.member()
    item = await h.listing(seller, status=status)
    resp = await client.patch(f"/api/v1/listings/{item.id}", json={"title": "x" * 5},
                              headers=seller.headers)  # fmt: skip
    assert resp.status_code == 403


async def test_quantity_cannot_drop_below_ordered(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    item = await h.listing(seller, quantity=5, quantity_available=5)
    await h.order(item, buyer, qty=3)
    url = f"/api/v1/listings/{item.id}"
    resp = await client.patch(url, json={"quantity": 2}, headers=seller.headers)
    assert (resp.status_code, h.code(resp)) == (409, "quantity_below_committed")
    resp = await client.patch(url, json={"quantity": 8}, headers=seller.headers)
    assert (resp.json()["quantity"], resp.json()["quantity_available"]) == (8, 5)


# --- owner status actions -------------------------------------------------------------------------


async def test_unpublishing_expires_open_offers(client: httpx.AsyncClient) -> None:
    """PLAN S4."""
    seller, buyer = await h.member(), await h.member()
    item = await h.listing(seller)
    offer = await h.offer(item, buyer)
    resp = await client.post(f"/api/v1/listings/{item.id}/status", json={"action": "unpublish"},
                             headers=seller.headers)  # fmt: skip
    assert resp.status_code == 200
    assert resp.json()["status"] == "draft"
    assert (await h.fetch(Offer, offer.id)).status == "expired"


@pytest.mark.parametrize(
    ("start", "action", "expect"),
    [
        ("draft", "publish", 200),
        ("published", "mark_sold", 200),
        ("published", "expire", 200),
        ("draft", "mark_sold", 409),
        ("sold", "publish", 409),
        ("suspended", "publish", 403),
        ("rejected", "publish", 403),
    ],
)
async def test_status_actions(
    client: httpx.AsyncClient, start: str, action: str, expect: int
) -> None:
    seller = await h.member()
    item = await h.listing(seller, status=start)
    resp = await client.post(f"/api/v1/listings/{item.id}/status", json={"action": action},
                             headers=seller.headers)  # fmt: skip
    assert resp.status_code == expect, resp.text


async def test_relist_needs_no_active_orders(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    item = await h.listing(seller, quantity=1, quantity_available=1)
    order = await h.order(item, buyer, qty=1)
    await h.set_fields(Listing, item.id, status="reserved")
    url = f"/api/v1/listings/{item.id}/status"
    resp = await client.post(url, json={"action": "relist"}, headers=seller.headers)
    assert (resp.status_code, h.code(resp)) == (409, "active_orders")
    await client.post(f"/api/v1/orders/{order.id}/actions", json={"action": "cancel"},
                      headers=buyer.headers)  # fmt: skip
    # cancel already returned the stock and republished
    assert (await h.fetch(Listing, item.id)).status == "published"


async def test_only_owner_changes_status(client: httpx.AsyncClient) -> None:
    item = await h.listing(await h.member())
    resp = await client.post(f"/api/v1/listings/{item.id}/status", json={"action": "expire"},
                             headers=(await h.member("admin")).headers)  # fmt: skip
    assert (resp.status_code, h.code(resp)) == (403, "not_listing_owner")  # admins use /admin


# --- views & favorites --------------------------------------------------------------------------


async def test_views_are_deduplicated_per_ip(client: httpx.AsyncClient) -> None:
    item = await h.listing(await h.member())
    for _ in range(3):
        assert (await client.post(f"/api/v1/listings/{item.id}/view")).status_code == 204
    assert (await h.fetch(Listing, item.id)).views_count == 1

    app = client._transport.app  # type: ignore[attr-defined]
    transport = httpx.ASGITransport(app=app, client=("10.0.0.9", 1234))
    other_ip = httpx.AsyncClient(transport=transport, base_url="https://testserver")
    async with other_ip:
        await other_ip.post(f"/api/v1/listings/{item.id}/view")
    assert (await h.fetch(Listing, item.id)).views_count == 2


async def test_view_of_private_listing_is_404(client: httpx.AsyncClient) -> None:
    item = await h.listing(await h.member(), status="draft")
    assert (await client.post(f"/api/v1/listings/{item.id}/view")).status_code == 404


async def test_favorites_are_idempotent(client: httpx.AsyncClient) -> None:
    user = await h.member()
    item = await h.listing(await h.member())
    path = f"/api/v1/listings/{item.id}/favorite"
    assert (await client.put(path, headers=user.headers)).status_code == 204
    assert (await client.put(path, headers=user.headers)).status_code == 204
    favs = (await client.get("/api/v1/me/favorites", headers=user.headers)).json()
    assert [f["id"] for f in favs] == [str(item.id)]
    assert (await client.delete(path, headers=user.headers)).status_code == 204
    assert (await client.get("/api/v1/me/favorites", headers=user.headers)).json() == []
    assert (await client.put(path)).status_code == 401


async def test_edit_nulls(client: httpx.AsyncClient) -> None:
    """null clears an optional field and is a 422, not a 500, for a required one."""
    seller = await h.member()
    url = f"/api/v1/listings/{(await h.listing(seller)).id}"
    resp = await client.patch(url, json={"breed": None}, headers=seller.headers)
    assert (resp.status_code, resp.json()["breed"]) == (200, None)
    for field in ("title", "quantity", "price", "description", "contact_phone", "photo_keys"):
        resp = await client.patch(url, json={field: None}, headers=seller.headers)
        assert (resp.status_code, h.code(resp)) == (422, "validation_error"), field
