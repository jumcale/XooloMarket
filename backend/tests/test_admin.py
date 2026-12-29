"""Admin endpoints (SPEC §6) and account deletion (SPEC §6, PLAN A1)."""

from decimal import Decimal

import httpx
import pytest
from sqlalchemy import func, select

from app.core.db import get_sessionmaker
from app.core.security import hash_password
from app.models import (
    DeliveryRequest,
    Favorite,
    Listing,
    Notification,
    Offer,
    Order,
    RefreshToken,
    Report,
    SellerContact,
    TransporterProfile,
    User,
)
from tests import api_helpers as h

pytestmark = pytest.mark.usefixtures("clean_db")

ADMIN_GETS = [
    "/api/v1/admin/overview",
    "/api/v1/admin/listings",
    "/api/v1/admin/users",
    "/api/v1/admin/reports",
    "/api/v1/admin/transporters",
    "/api/v1/admin/orders",
]


async def test_admin_endpoints_need_an_admin(client: httpx.AsyncClient) -> None:
    user, admin = await h.member(), await h.member("admin")
    for path in ADMIN_GETS:
        assert (await client.get(path)).status_code == 401, path
        resp = await client.get(path, headers=user.headers)
        assert (resp.status_code, h.code(resp)) == (403, "admin_only"), path
        assert (await client.get(path, headers=admin.headers)).status_code == 200, path


async def test_overview_money_is_per_currency(client: httpx.AsyncClient) -> None:
    admin, seller, buyer = await h.member("admin"), await h.member(), await h.member()
    await h.order(await h.listing(seller, price=Decimal("85.10")), buyer, status="completed")
    await h.order(
        await h.listing(seller, currency="SLSH", price=Decimal("1000")), buyer, status="completed"
    )
    await h.order(await h.listing(seller), buyer, status="created")  # not completed: no GMV
    data = (await client.get("/api/v1/admin/overview", headers=admin.headers)).json()
    assert data["gmv"] == {"USD": "85.10", "SLSH": "1000.00"}
    assert data["commission"] == {"USD": "4.26", "SLSH": "50.00"}
    assert data["orders_by_status"] == {"completed": 2, "created": 1}


async def test_admin_listing_moderation(client: httpx.AsyncClient) -> None:
    admin, seller, buyer = await h.member("admin"), await h.member(), await h.member()
    item = await h.listing(seller)
    offer = await h.offer(item, buyer)
    resp = await client.patch(
        f"/api/v1/admin/listings/{item.id}",
        headers=admin.headers,
        json={"veterinarian_verified": True, "featured": True, "status": "suspended"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["veterinarian_verified"], body["featured"], body["status"]) == (
        True,
        True,
        "suspended",
    )
    assert (await h.fetch(Offer, offer.id)).status == "expired"  # PLAN S4
    owner_edit = await client.patch(
        f"/api/v1/listings/{item.id}", json={"title": "Ri cusub"}, headers=seller.headers
    )
    assert owner_edit.status_code == 403

    reserved = await h.listing(seller, quantity=1, quantity_available=1)
    await h.order(reserved, buyer, qty=1)
    await h.set_fields(Listing, reserved.id, status="reserved")
    blocked = await client.patch(
        f"/api/v1/admin/listings/{reserved.id}", json={"status": "draft"}, headers=admin.headers
    )
    assert (blocked.status_code, h.code(blocked)) == (409, "active_orders")  # PLAN S13


async def test_admin_user_flags_and_deactivation(client: httpx.AsyncClient) -> None:
    admin = await h.member("admin")
    user = await h.member(password_hash=hash_password("correct-horse-battery"))
    login = await client.post(
        "/api/v1/auth/login", json={"email": user.user.email, "password": "correct-horse-battery"}
    )
    assert login.status_code == 200

    resp = await client.patch(
        f"/api/v1/admin/users/{user.id}",
        headers=admin.headers,
        json={"identity_verified": True, "is_active": False},
    )
    assert resp.status_code == 200
    assert (resp.json()["identity_verified"], resp.json()["is_active"]) == (True, False)
    async with get_sessionmaker()() as db:
        live = await db.scalar(select(func.count()).where(RefreshToken.revoked_at.is_(None)))
    assert live == 0  # signed out everywhere
    assert (await client.get("/api/v1/auth/me", headers=user.headers)).status_code == 401

    self_off = await client.patch(
        f"/api/v1/admin/users/{admin.id}", json={"is_active": False}, headers=admin.headers
    )
    assert (self_off.status_code, h.code(self_off)) == (409, "cannot_deactivate_self")
    role = await client.patch(
        f"/api/v1/admin/users/{user.id}", json={"role": "admin"}, headers=admin.headers
    )
    assert role.status_code == 422  # no promotion endpoint (SPEC §3)

    found = await client.get(
        "/api/v1/admin/users", params={"q": user.user.email[:8]}, headers=admin.headers
    )
    assert [u["id"] for u in found.json()["items"]] == [str(user.id)]


async def test_admin_reports_and_transporters(client: httpx.AsyncClient) -> None:
    admin, reporter = await h.member("admin"), await h.member()
    driver, profile = await h.transporter(verified=False)
    async with get_sessionmaker()() as db:
        report = Report(
            reporter_id=reporter.id, target_type="user", target_id=driver.id, reason="fraud"
        )
        db.add(report)
        await db.commit()
    resp = await client.patch(
        f"/api/v1/admin/reports/{report.id}",
        headers=admin.headers,
        json={"status": "resolved", "admin_note": "Checked"},
    )
    assert (resp.json()["status"], resp.json()["admin_note"]) == ("resolved", "Checked")
    open_only = await client.get(
        "/api/v1/admin/reports", params={"status": "open"}, headers=admin.headers
    )
    assert open_only.json() == []

    verify = await client.patch(
        f"/api/v1/admin/transporters/{profile.id}", json={"verified": True}, headers=admin.headers
    )
    assert verify.json()["verified"] is True
    assert (await h.fetch(TransporterProfile, profile.id)).verified


@pytest.mark.parametrize(
    ("outcome", "order_status", "payment", "stock", "listing_status", "delivery"),
    [
        ("cancelled", "cancelled", "refunded", 1, "published", "cancelled"),
        ("completed", "completed", "simulated_paid", 0, "sold", "in_transit"),
    ],
)
async def test_resolve_dispute(
    client: httpx.AsyncClient,
    outcome: str,
    order_status: str,
    payment: str,
    stock: int,
    listing_status: str,
    delivery: str,
) -> None:
    admin, seller, buyer = await h.member("admin"), await h.member(), await h.member()
    _, profile = await h.transporter()
    item = await h.listing(seller, quantity=1, quantity_available=1)
    order = await h.order(item, buyer, status="disputed", qty=1)
    await h.set_fields(Listing, item.id, status="reserved")
    request = await h.delivery(order, profile, "in_transit")

    no_note = await client.post(
        f"/api/v1/admin/orders/{order.id}/resolve", json={"outcome": outcome}, headers=admin.headers
    )
    assert no_note.status_code == 422
    resp = await client.post(
        f"/api/v1/admin/orders/{order.id}/resolve",
        headers=admin.headers,
        json={"outcome": outcome, "note": "Both parties agreed"},
    )
    assert resp.status_code == 200, resp.text
    assert (resp.json()["status"], resp.json()["payment_status"]) == (order_status, payment)
    listing = await h.fetch(Listing, item.id)
    assert (listing.quantity_available, listing.status) == (stock, listing_status)
    assert (await h.fetch(DeliveryRequest, request.id)).status == delivery

    again = await client.post(
        f"/api/v1/admin/orders/{order.id}/resolve",
        headers=admin.headers,
        json={"outcome": outcome, "note": "again"},
    )
    assert (again.status_code, h.code(again)) == (409, "invalid_transition")
    party = await client.post(
        f"/api/v1/admin/orders/{order.id}/resolve",
        headers=buyer.headers,
        json={"outcome": "cancelled", "note": "please"},
    )
    assert party.status_code == 403


# --- account deletion ---------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["payment_confirmed", "in_transit", "received", "disputed"])
async def test_delete_blocked_by_active_orders(client: httpx.AsyncClient, status: str) -> None:
    seller, buyer = await h.member(), await h.member()
    await h.order(await h.listing(seller), buyer, status=status)
    for who in (seller, buyer):
        resp = await client.request(
            "DELETE", "/api/v1/me", json={"confirm": "DELETE"}, headers=who.headers
        )
        assert (resp.status_code, h.code(resp)) == (409, "active_orders")


async def test_delete_blocked_by_transport_jobs(client: httpx.AsyncClient) -> None:
    seller, buyer = await h.member(), await h.member()
    driver, profile = await h.transporter()
    order = await h.order(await h.listing(seller), buyer, status="transport_requested")
    await h.delivery(order, profile, "accepted")
    await h.set_fields(Order, order.id, status="completed")  # isolate the delivery check
    resp = await client.request(
        "DELETE", "/api/v1/me", json={"confirm": "DELETE"}, headers=driver.headers
    )
    assert (resp.status_code, h.code(resp)) == (409, "active_deliveries")


async def test_delete_account(client: httpx.AsyncClient) -> None:
    me = await h.member(phone="252634999000", password_hash=hash_password("correct-horse-battery"))
    buyer, other_seller = await h.member(), await h.member()
    my_listing = await h.listing(me, quantity=3, quantity_available=3)
    incoming = await h.offer(my_listing, buyer)
    unpaid = await h.order(my_listing, buyer, status="created", qty=1)
    finished = await h.order(my_listing, buyer, status="completed", qty=1)
    their_listing = await h.listing(other_seller)
    my_offer = await h.offer(their_listing, me)
    async with get_sessionmaker()() as db:
        db.add_all(
            [
                Favorite(user_id=me.id, listing_id=their_listing.id),
                Notification(user_id=me.id, type="x", params={}),
            ]
        )
        await db.commit()
    await client.post(
        "/api/v1/auth/login", json={"email": me.user.email, "password": "correct-horse-battery"}
    )

    unconfirmed = await client.request(
        "DELETE", "/api/v1/me", json={"confirm": "yes"}, headers=me.headers
    )
    assert unconfirmed.status_code == 422
    resp = await client.request(
        "DELETE", "/api/v1/me", json={"confirm": "DELETE"}, headers=me.headers
    )
    assert resp.status_code == 204

    user = await h.fetch(User, me.id)
    assert user.email == f"deleted+{me.id}@invalid"
    assert (user.full_name, user.phone, user.is_active) == ("Deleted user", None, False)
    assert user.deleted_at is not None
    assert (await h.fetch(Listing, my_listing.id)).status == "expired"
    assert (await h.fetch(Offer, incoming.id)).status == "expired"
    assert (await h.fetch(Offer, my_offer.id)).status == "withdrawn"
    assert (await h.fetch(Order, unpaid.id)).status == "cancelled"
    assert (await h.fetch(Order, finished.id)).status == "completed"  # kept for the buyer
    async with get_sessionmaker()() as db:
        for model, column in (
            (SellerContact, SellerContact.listing_id),
            (Favorite, Favorite.user_id),
            (Notification, Notification.user_id),
        ):
            key = my_listing.id if model is SellerContact else me.id
            assert (
                await db.scalar(select(func.count()).select_from(model).where(column == key)) == 0
            )
        live = await db.scalar(
            select(func.count()).where(
                RefreshToken.user_id == me.id, RefreshToken.revoked_at.is_(None)
            )
        )
    assert live == 0
    assert (await client.get("/api/v1/auth/me", headers=me.headers)).status_code == 401
    relogin = await client.post(
        "/api/v1/auth/login", json={"email": me.user.email, "password": "correct-horse-battery"}
    )
    assert relogin.status_code == 401
