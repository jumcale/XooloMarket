"""The signed-in user's own listings and profile."""

import httpx
import pytest

from app.models import User
from tests import api_helpers as h

pytestmark = pytest.mark.usefixtures("clean_db")


async def test_my_listings_include_every_status_but_only_mine(client: httpx.AsyncClient) -> None:
    me, other = await h.member(), await h.member()
    draft = await h.listing(me, status="draft")
    live = await h.listing(me)
    locked = await h.listing(me, status="suspended")
    await h.listing(other)

    rows = (await client.get("/api/v1/me/listings", headers=me.headers)).json()
    actions = {r["id"]: r["allowed_status_actions"] for r in rows}
    assert actions == {
        str(draft.id): ["publish"],
        str(live.id): ["unpublish", "mark_sold", "expire"],
        str(locked.id): [],
    }


async def test_update_profile(client: httpx.AsyncClient) -> None:
    me = await h.member(phone="252634000111", phone_verified=True)
    same = {"full_name": "  Cali Xasan ", "preferred_lang": "en", "phone": "+252 63 400 0111"}
    resp = await client.patch("/api/v1/me", json=same, headers=me.headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["full_name"], body["preferred_lang"]) == ("Cali Xasan", "en")
    assert body["phone_verified"] is True  # the same number, written differently

    resp = await client.patch("/api/v1/me", json={"phone": "252634000222"}, headers=me.headers)
    assert (resp.json()["phone"], resp.json()["phone_verified"]) == ("252634000222", False)
    resp = await client.patch("/api/v1/me", json={"phone": None}, headers=me.headers)
    assert resp.json()["phone"] is None
    assert (await h.fetch(User, me.id)).full_name == "Cali Xasan"  # untouched fields stay


@pytest.mark.parametrize(
    "body",
    [
        {"role": "admin"},
        {"email": "new@example.test"},
        {"phone_verified": True},
        {"full_name": "  "},
        {"phone": "12"},
    ],
)
async def test_profile_rejects_protected_and_bad_fields(
    client: httpx.AsyncClient, body: dict[str, object]
) -> None:
    me = await h.member()
    resp = await client.patch("/api/v1/me", json=body, headers=me.headers)
    assert resp.status_code == 422
