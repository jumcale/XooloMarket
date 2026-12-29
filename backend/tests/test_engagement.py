"""Procurement and matching, public reviews, notifications inbox, reports."""

from decimal import Decimal
from typing import Any

import httpx
import pytest

from app.core.db import get_sessionmaker
from app.models import Notification, Review
from tests import api_helpers as h

pytestmark = pytest.mark.usefixtures("clean_db")


def request_body(**overrides: Any) -> dict[str, Any]:
    return {
        "company_name": "Berbera Export",
        "contact_name": "Maxamuud Jaamac",
        "species": "goat",
        "quantity": 100,
    } | overrides


# --- procurement --------------------------------------------------------------------------------


async def test_procurement_crud_and_visibility(client: httpx.AsyncClient) -> None:
    owner, other = await h.member(), await h.member()
    resp = await client.post(
        "/api/v1/procurement", json=request_body(budget="5000"), headers=owner.headers
    )
    assert resp.status_code == 201, resp.text
    rid = resp.json()["id"]
    assert (resp.json()["status"], resp.json()["owner_id"]) == ("open", str(owner.id))

    public = await client.get("/api/v1/procurement")  # guests browse
    assert [r["id"] for r in public.json()] == [rid]
    assert public.json()[0]["is_owner"] is False

    edit = await client.patch(
        f"/api/v1/procurement/{rid}", json={"quantity": 150}, headers=other.headers
    )
    assert (edit.status_code, h.code(edit)) == (403, "not_owner")
    blank = await client.patch(
        f"/api/v1/procurement/{rid}", json={"quantity": None}, headers=owner.headers
    )
    assert blank.status_code == 422
    close = await client.patch(
        f"/api/v1/procurement/{rid}", json={"status": "closed"}, headers=owner.headers
    )
    assert close.json()["status"] == "closed"
    assert (await client.get("/api/v1/procurement")).json() == []  # closed: off the public list
    assert (await client.get(f"/api/v1/procurement/{rid}")).status_code == 404
    mine = await client.get("/api/v1/procurement", params={"mine": True}, headers=owner.headers)
    assert [r["id"] for r in mine.json()] == [rid]


@pytest.mark.parametrize(
    "body",
    [
        {"age_min_years": "4", "age_max_years": "2"},
        {"weight_min_kg": "50", "weight_max_kg": "20"},
        {"quantity": 0},
        {"owner_id": "00000000-0000-0000-0000-000000000000"},
    ],
)
async def test_procurement_validation(client: httpx.AsyncClient, body: dict[str, Any]) -> None:
    resp = await client.post(
        "/api/v1/procurement", json=request_body(**body), headers=(await h.member()).headers
    )
    assert resp.status_code == 422


async def test_procurement_matching(client: httpx.AsyncClient) -> None:
    buyer, seller = await h.member(), await h.member()
    good = await h.listing(
        seller,
        sex="male",
        age_years=Decimal("2"),
        weight_kg=Decimal("35"),
        quantity=60,
        quantity_available=40,
    )
    mixed_unknown = await h.listing(seller, sex="mixed", quantity_available=5)
    await h.listing(seller, sex="female")  # wrong sex
    await h.listing(seller, age_years=Decimal("6"))  # too old
    await h.listing(seller, region="awdal", district="borama")  # wrong region
    await h.listing(seller, species="sheep")  # wrong species
    await h.listing(seller, status="draft")  # not published
    await h.listing(buyer)  # the requester's own listing

    created = await client.post(
        "/api/v1/procurement",
        json=request_body(
            sex="male",
            age_min_years="1",
            age_max_years="3",
            weight_min_kg="30",
            origin_region="togdheer",
        ),
        headers=buyer.headers,
    )
    matches = (await client.get(f"/api/v1/procurement/{created.json()['id']}/matches")).json()
    assert [m["listing"]["id"] for m in matches] == [str(good.id), str(mixed_unknown.id)]
    assert [m["coverage"] for m in matches] == ["0.40", "0.05"]


# --- reviews ------------------------------------------------------------------------------------


async def test_public_review_summary(client: httpx.AsyncClient) -> None:
    seller = await h.member()
    for rating, accuracy in ((5, 5), (4, None)):
        buyer = await h.member(full_name="Faadumo Cali Xasan")
        order = await h.order(await h.listing(seller), buyer, status="completed")
        async with get_sessionmaker()() as db:
            db.add(
                Review(
                    order_id=order.id,
                    listing_id=order.listing_id,
                    reviewer_id=buyer.id,
                    reviewee_id=seller.id,
                    rating=rating,
                    accuracy=accuracy,
                    comment="Fiican",
                )
            )
            await db.commit()

    resp = await client.get(f"/api/v1/users/{seller.id}/reviews")  # public
    assert resp.status_code == 200
    data = resp.json()
    assert (data["rating_avg"], data["rating_count"]) == ("4.50", 2)
    assert data["subratings"]["accuracy"] == "5.00"
    assert data["subratings"]["delivery"] is None
    assert {r["reviewer_name"] for r in data["recent"]} == {"Faadumo"}  # first name only
    assert (
        await client.get("/api/v1/users/00000000-0000-0000-0000-000000000000/reviews")
    ).status_code == 404


# --- notifications ------------------------------------------------------------------------------


async def test_notifications_own_only(client: httpx.AsyncClient) -> None:
    me, other = await h.member(), await h.member()
    async with get_sessionmaker()() as db:
        mine = [
            Notification(user_id=me.id, type="offer_received", params={"n": i}) for i in range(3)
        ]
        theirs = Notification(user_id=other.id, type="offer_received", params={})
        db.add_all([*mine, theirs])
        await db.commit()

    inbox = (await client.get("/api/v1/me/notifications", headers=me.headers)).json()
    assert (len(inbox["items"]), inbox["unread_count"]) == (3, 3)

    # Marking someone else's notification does nothing.
    resp = await client.post(
        "/api/v1/me/notifications/read", json={"ids": [str(theirs.id)]}, headers=me.headers
    )
    assert resp.json() == {"updated": 0}
    resp = await client.post(
        "/api/v1/me/notifications/read", json={"ids": [str(mine[0].id)]}, headers=me.headers
    )
    assert resp.json() == {"updated": 1}
    resp = await client.post(
        "/api/v1/me/notifications/read", json={"all": True}, headers=me.headers
    )
    assert resp.json() == {"updated": 2}
    other_inbox = (await client.get("/api/v1/me/notifications", headers=other.headers)).json()
    assert other_inbox["unread_count"] == 1
    bad = await client.post("/api/v1/me/notifications/read", json={}, headers=me.headers)
    assert bad.status_code == 422


async def test_actions_create_notifications_for_the_other_party(
    client: httpx.AsyncClient,
) -> None:
    seller, buyer = await h.member(), await h.member()
    item = await h.listing(seller)
    await client.post(
        f"/api/v1/listings/{item.id}/offers",
        json={"quantity": 1, "amount": "60"},
        headers=buyer.headers,
    )
    seller_inbox = (await client.get("/api/v1/me/notifications", headers=seller.headers)).json()
    assert [n["type"] for n in seller_inbox["items"]] == ["offer_received"]
    assert seller_inbox["items"][0]["params"]["listing_title"] == item.title
    buyer_inbox = (await client.get("/api/v1/me/notifications", headers=buyer.headers)).json()
    assert buyer_inbox["items"] == []


# --- reports ------------------------------------------------------------------------------------


async def test_reports(client: httpx.AsyncClient) -> None:
    reporter, seller = await h.member(), await h.member()
    item = await h.listing(seller)
    draft = await h.listing(seller, status="draft")
    ok = await client.post(
        "/api/v1/reports",
        headers=reporter.headers,
        json={
            "target_type": "listing",
            "target_id": str(item.id),
            "reason": "misleading",
            "details": "Sawirradu ma waafaqsana",
        },
    )
    assert ok.status_code == 201
    hidden = await client.post(
        "/api/v1/reports",
        headers=reporter.headers,
        json={"target_type": "listing", "target_id": str(draft.id), "reason": "spam"},
    )
    assert hidden.status_code == 404
    user_report = await client.post(
        "/api/v1/reports",
        headers=reporter.headers,
        json={"target_type": "user", "target_id": str(seller.id), "reason": "fraud"},
    )
    assert user_report.status_code == 201
    self_report = await client.post(
        "/api/v1/reports",
        headers=reporter.headers,
        json={"target_type": "user", "target_id": str(reporter.id), "reason": "fraud"},
    )
    assert self_report.status_code == 404
    bad_reason = await client.post(
        "/api/v1/reports",
        headers=reporter.headers,
        json={"target_type": "user", "target_id": str(seller.id), "reason": "dislike"},
    )
    assert bad_reason.status_code == 422

    mine = await client.get("/api/v1/me/reports", headers=reporter.headers)
    assert len(mine.json()) == 2
    assert (await client.get("/api/v1/me/reports", headers=seller.headers)).json() == []
    assert (await client.post("/api/v1/reports", json={})).status_code == 401
