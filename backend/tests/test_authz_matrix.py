"""The SPEC §4 authorization matrix, row by row, against services/permissions.py.

Columns: guest, owner/party, other user, admin. These tests exercise the rule functions directly
with in-memory objects. Prompts 4 and 5 extend this file with endpoint-level checks (status codes:
401 for guests, 404 for non-parties on private resources, 403 for visible-but-forbidden actions).
"""

import uuid
from datetime import UTC, datetime

import pytest

from app.models import DeliveryRequest, Listing, Notification, Offer, Order, Report, User
from app.models.enums import OrderStatus
from app.services import permissions as p


def make_user(role: str = "user", **kw: object) -> User:
    return User(id=uuid.uuid4(), email=f"{uuid.uuid4().hex}@x.test", full_name="U",
                password_hash="x", role=role, is_active=True, deleted_at=None, **kw)  # fmt: skip


@pytest.fixture
def owner() -> User:
    return make_user()


@pytest.fixture
def other() -> User:
    return make_user()


@pytest.fixture
def admin() -> User:
    return make_user(role="admin")


def listing_of(seller: User, status: str = "published") -> Listing:
    return Listing(id=uuid.uuid4(), seller_id=seller.id, status=status,
                   seller_name_snapshot=seller.full_name)  # fmt: skip


def order_between(buyer: User, seller: User, status: str = "created") -> Order:
    return Order(id=uuid.uuid4(), buyer_id=buyer.id, seller_id=seller.id, status=status)


PUBLIC = ["published", "reserved", "sold"]
PRIVATE = ["draft", "pending_review", "expired", "suspended", "rejected"]


# --- Read published / reserved / sold listing: everyone -----------------------------------------


@pytest.mark.parametrize("status", PUBLIC)
def test_public_listing_readable_by_all(status: str, owner: User, other: User, admin: User) -> None:
    listing = listing_of(owner, status)
    for actor in (None, owner, other, admin):
        assert p.can_read_listing(actor, listing)


# --- Read draft / suspended / rejected listing: owner + admin -----------------------------------


@pytest.mark.parametrize("status", PRIVATE)
def test_private_listing_only_owner_and_admin(
    status: str, owner: User, other: User, admin: User
) -> None:
    listing = listing_of(owner, status)
    assert not p.can_read_listing(None, listing)
    assert p.can_read_listing(owner, listing)
    assert not p.can_read_listing(other, listing)
    assert p.can_read_listing(admin, listing)


# --- Create listing: any member ------------------------------------------------------------------


def test_create_listing(owner: User, admin: User) -> None:
    assert not p.can_create_listing(None)
    assert p.can_create_listing(owner)
    assert p.can_create_listing(admin)


# --- Edit listing fields: owner unless suspended/rejected (and sold, PLAN S10); admin always -----


@pytest.mark.parametrize("status", ["draft", "published", "reserved", "expired", "pending_review"])
def test_owner_can_edit(status: str, owner: User, other: User, admin: User) -> None:
    listing = listing_of(owner, status)
    assert not p.can_edit_listing(None, listing)
    assert p.can_edit_listing(owner, listing)
    assert not p.can_edit_listing(other, listing)
    assert p.can_edit_listing(admin, listing)


@pytest.mark.parametrize("status", ["suspended", "rejected", "sold"])
def test_owner_cannot_edit_locked_listing(status: str, owner: User, admin: User) -> None:
    listing = listing_of(owner, status)
    assert not p.can_edit_listing(owner, listing)
    assert p.can_edit_listing(admin, listing)


# --- Verification flags, featured, suspend/reject: admin only ------------------------------------


def test_moderation_admin_only(owner: User, admin: User) -> None:
    assert not p.can_moderate_listing(None)
    assert not p.can_moderate_listing(owner)
    assert p.can_moderate_listing(admin)


# --- Read seller contact: owner; buyer with paid, non-cancelled order; admin ---------------------

UNLOCKING = sorted(s.value for s in p.CONTACT_UNLOCKING_ORDER_STATUSES)
LOCKING = sorted({s.value for s in OrderStatus} - set(UNLOCKING))


def test_contact_owner_admin_guest(owner: User, other: User, admin: User) -> None:
    listing = listing_of(owner)
    assert p.can_read_seller_contact(owner, listing, [])
    assert p.can_read_seller_contact(admin, listing, [])
    assert not p.can_read_seller_contact(None, listing, ["completed"])  # guests never
    assert not p.can_read_seller_contact(other, listing, [])


@pytest.mark.parametrize("status", UNLOCKING)
def test_contact_unlocks_for_paid_buyer(status: str, owner: User, other: User) -> None:
    assert p.can_read_seller_contact(other, listing_of(owner), [status])


@pytest.mark.parametrize("status", LOCKING)
def test_contact_stays_locked(status: str, owner: User, other: User) -> None:
    # created, payment_initiated, cancelled
    assert not p.can_read_seller_contact(other, listing_of(owner), [status])


def test_contact_relocks_after_cancel_unless_another_order_qualifies(
    owner: User, other: User
) -> None:
    listing = listing_of(owner)
    assert not p.can_read_seller_contact(other, listing, ["cancelled"])
    assert p.can_read_seller_contact(other, listing, ["cancelled", "payment_confirmed"])


def test_unlocking_set_matches_plan_s2() -> None:
    assert set(LOCKING) == {"created", "payment_initiated", "cancelled"}


# --- Create offer: not on own listing ------------------------------------------------------------


def test_create_offer(owner: User, other: User, admin: User) -> None:
    listing = listing_of(owner)
    assert not p.can_create_offer(None, listing)
    assert not p.can_create_offer(owner, listing)
    assert p.can_create_offer(other, listing)
    assert p.can_create_offer(admin, listing)
    assert not p.can_create_offer(admin, listing_of(admin))


# --- Read offer / order: buyer or seller; admin --------------------------------------------------


def test_read_offer(owner: User, other: User, admin: User) -> None:
    buyer = make_user()
    offer = Offer(id=uuid.uuid4(), buyer_id=buyer.id, seller_id=owner.id)
    assert not p.can_read_offer(None, offer)
    assert p.can_read_offer(buyer, offer)
    assert p.can_read_offer(owner, offer)
    assert not p.can_read_offer(other, offer)
    assert p.can_read_offer(admin, offer)


def test_read_order(owner: User, other: User, admin: User) -> None:
    buyer = make_user()
    order = order_between(buyer, owner)
    assert not p.can_read_order(None, order)
    assert p.can_read_order(buyer, order)
    assert p.can_read_order(owner, order)
    assert not p.can_read_order(other, order)
    assert p.can_read_order(admin, order)


# --- Read delivery request: buyer, seller, assigned transporter; admin ---------------------------


def test_read_delivery_request(owner: User, other: User, admin: User) -> None:
    buyer, transporter = make_user(), make_user()
    order = order_between(buyer, owner, "transport_requested")
    request = DeliveryRequest(id=uuid.uuid4(), order_id=order.id)

    def can(actor: User | None, assigned: uuid.UUID | None = transporter.id) -> bool:
        return p.can_read_delivery_request(actor, request, order, assigned)

    assert not can(None)
    assert can(buyer)
    assert can(owner)
    assert can(transporter)
    assert not can(transporter, assigned=None)  # unassigned: not via this rule
    assert not can(other)
    assert can(admin)


def test_delivery_request_must_belong_to_order(owner: User, admin: User) -> None:
    order = order_between(make_user(), owner)
    stray = DeliveryRequest(id=uuid.uuid4(), order_id=uuid.uuid4())
    assert not p.can_read_delivery_request(admin, stray, order, None)


# --- Create review: order buyer only; admin cannot -----------------------------------------------


def test_create_review(owner: User, other: User, admin: User) -> None:
    buyer = make_user()
    order = order_between(buyer, owner, "received")
    assert not p.can_create_review(None, order)
    assert p.can_create_review(buyer, order)
    assert not p.can_create_review(owner, order)
    assert not p.can_create_review(other, order)
    assert not p.can_create_review(admin, order)


# --- Notifications: own only, admin included -----------------------------------------------------


def test_notifications_own_only(owner: User, other: User, admin: User) -> None:
    note = Notification(id=uuid.uuid4(), user_id=owner.id)
    assert not p.can_access_notification(None, note)
    assert p.can_access_notification(owner, note)
    assert not p.can_access_notification(other, note)
    assert not p.can_access_notification(admin, note)


# --- Reports: create; read own; admin reads all and resolves -------------------------------------


def test_reports(owner: User, other: User, admin: User) -> None:
    report = Report(id=uuid.uuid4(), reporter_id=owner.id)
    assert not p.can_create_report(None)
    assert p.can_create_report(owner)
    assert p.can_read_report(owner, report)
    assert not p.can_read_report(other, report)
    assert not p.can_read_report(None, report)
    assert p.can_read_report(admin, report)
    assert not p.can_resolve_report(owner)
    assert p.can_resolve_report(admin)


# --- Admin endpoints -----------------------------------------------------------------------------


def test_admin_endpoints(owner: User, admin: User) -> None:
    assert not p.can_use_admin_endpoints(None)
    assert not p.can_use_admin_endpoints(owner)
    assert p.can_use_admin_endpoints(admin)


# --- Disabled accounts lose every member permission ----------------------------------------------


@pytest.mark.parametrize(
    "change", [{"is_active": False}, {"deleted_at": datetime(2026, 1, 1, tzinfo=UTC)}]
)
def test_disabled_accounts_are_treated_as_guests(change: dict[str, object], owner: User) -> None:
    disabled_admin = make_user(role="admin")
    for key, value in change.items():
        setattr(disabled_admin, key, value)
        setattr(owner, key, value)
    listing = listing_of(owner, "draft")
    assert not p.can_read_listing(owner, listing)
    assert not p.can_edit_listing(owner, listing)
    assert not p.can_create_listing(owner)
    assert not p.can_use_admin_endpoints(disabled_admin)
    assert not p.can_read_listing(disabled_admin, listing)


# --- How a "no" becomes a response ---------------------------------------------------------------


def test_ensure_helpers_map_to_404_and_403() -> None:
    from app.core.errors import AppError

    with pytest.raises(AppError) as hidden:
        p.ensure_visible(False)
    assert hidden.value.status_code == 404

    with pytest.raises(AppError) as denied:
        p.ensure_allowed(False, "own_listing")
    assert (denied.value.status_code, denied.value.code) == (403, "own_listing")

    p.ensure_visible(True)
    p.ensure_allowed(True)


# --- Endpoint-level dependency checks (guest → 401, user → 403 on admin) -------------------------


@pytest.mark.usefixtures("clean_db")
async def test_admin_dependency(app, client) -> None:  # type: ignore[no-untyped-def]
    from fastapi import APIRouter

    from app.api.deps import AdminUser
    from app.core.db import get_sessionmaker
    from app.core.security import create_access_token, hash_password

    router = APIRouter()

    @router.get("/_probe/admin")
    async def probe(user: AdminUser) -> dict[str, str]:
        return {"id": str(user.id)}

    if not any(getattr(r, "path", "") == "/_probe/admin" for r in app.routes):
        app.include_router(router)

    async with get_sessionmaker()() as db:
        regular = User(email="u@x.test", full_name="U", password_hash=hash_password("x" * 10))
        boss = User(email="a@x.test", full_name="A", password_hash="x", role="admin")
        db.add_all([regular, boss])
        await db.commit()

    assert (await client.get("/_probe/admin")).status_code == 401
    user_token = create_access_token(regular.id).token
    resp = await client.get("/_probe/admin", headers={"Authorization": f"Bearer {user_token}"})
    assert (resp.status_code, resp.json()["code"]) == (403, "admin_only")
    admin_token = create_access_token(boss.id).token
    resp = await client.get("/_probe/admin", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200


# --- Endpoint level (Prompt 4): 401 for guests, 404 for outsiders, parties and admin can read ---

WRITE_ENDPOINTS = [
    ("post", "/api/v1/listings"),
    ("patch", "/api/v1/listings/{listing}"),
    ("post", "/api/v1/listings/{listing}/status"),
    ("get", "/api/v1/listings/{listing}/contact"),
    ("put", "/api/v1/listings/{listing}/favorite"),
    ("delete", "/api/v1/listings/{listing}/favorite"),
    ("post", "/api/v1/listings/{listing}/offers"),
    ("post", "/api/v1/uploads/images"),
    ("post", "/api/v1/offers/{offer}/actions"),
    ("get", "/api/v1/offers/{offer}"),
    ("get", "/api/v1/orders/{order}"),
    ("post", "/api/v1/orders/{order}/actions"),
    ("get", "/api/v1/me/offers"),
    ("get", "/api/v1/me/orders"),
    ("get", "/api/v1/me/favorites"),
    ("get", "/api/v1/me/listings"),
    ("patch", "/api/v1/me"),
]


@pytest.mark.usefixtures("clean_db")
async def test_guests_get_401_on_member_endpoints(client) -> None:  # type: ignore[no-untyped-def]
    from tests import api_helpers as h

    seller, buyer = await h.member(), await h.member()
    item = await h.listing(seller)
    order = await h.order(item, buyer)
    ids = {"listing": item.id, "offer": order.offer_id, "order": order.id}
    for method, path in WRITE_ENDPOINTS:
        resp = await client.request(method, path.format(**ids), json={})
        assert resp.status_code == 401, (method, path, resp.status_code)


@pytest.mark.usefixtures("clean_db")
async def test_private_trade_resources_are_404_to_outsiders(client) -> None:  # type: ignore[no-untyped-def]
    from tests import api_helpers as h

    seller, buyer = await h.member(), await h.member()
    outsider, admin = await h.member(), await h.member("admin")
    order = await h.order(await h.listing(seller), buyer)
    for path in (f"/api/v1/offers/{order.offer_id}", f"/api/v1/orders/{order.id}"):
        assert (await client.get(path, headers=outsider.headers)).status_code == 404
        for reader in (buyer, seller, admin):
            assert (await client.get(path, headers=reader.headers)).status_code == 200
    # An unknown ID looks exactly like someone else's (IDs aren't confirmed to outsiders).
    unknown = await client.get(f"/api/v1/orders/{uuid.uuid4()}", headers=outsider.headers)
    assert unknown.status_code == 404
    mine = await client.get("/api/v1/me/orders", headers=outsider.headers)
    assert mine.json() == []


# --- Read seller contact: the assigned transporter during the job (PLAN Q3) ---------------------


@pytest.mark.parametrize(
    ("delivery_status", "allowed"),
    [
        ("requested", False),
        ("quoted", False),
        ("accepted", True),
        ("pickup_scheduled", True),
        ("picked_up", True),
        ("in_transit", True),
        ("delivered", False),
        ("confirmed", False),
        ("cancelled", False),
    ],
)
def test_contact_for_assigned_transporter(
    delivery_status: str, allowed: bool, owner: User, other: User
) -> None:
    assert p.can_read_seller_contact(other, listing_of(owner), [], [delivery_status]) is allowed
    assert not p.can_read_seller_contact(None, listing_of(owner), [], [delivery_status])
