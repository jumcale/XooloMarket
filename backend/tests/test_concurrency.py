"""SPEC §10: two simultaneous accepts competing for the last unit produce exactly one order.

Two independent sessions (two database connections) run the accept procedure at the same time
with asyncio.gather. The listing row lock (SELECT ... FOR UPDATE) makes the second wait for the
first to commit, then re-check stock and fail with 409.
"""

import asyncio

import pytest
from sqlalchemy import func, select

from app.core.db import get_sessionmaker
from app.core.errors import AppError
from app.models import Listing, Offer, Order
from app.services import offers as offer_svc
from tests import api_helpers as h

pytestmark = pytest.mark.usefixtures("clean_db")


async def _accept(offer_id: object, seller: h.Member) -> str:
    async with get_sessionmaker()() as db:
        try:
            await offer_svc.act(db, seller.user, offer_id, "accept")  # type: ignore[arg-type]
            return "ok"
        except AppError as exc:
            return f"{exc.status_code}:{exc.code}"


@pytest.mark.parametrize("round_", range(5))  # repeat to shake out timing luck
async def test_two_accepts_for_the_last_unit_create_one_order(round_: int) -> None:
    seller, a, b = await h.member(), await h.member(), await h.member()
    item = await h.listing(seller, quantity=1, quantity_available=1)
    offer_a = await h.offer(item, a, quantity=1)
    offer_b = await h.offer(item, b, quantity=1)

    results = await asyncio.gather(_accept(offer_a.id, seller), _accept(offer_b.id, seller))

    # The winner sells the last unit, which also expires every other open offer (PLAN S4), so
    # the loser finds its offer expired once it gets the lock.
    assert sorted(results) == ["409:invalid_transition", "ok"]
    async with get_sessionmaker()() as db:
        assert await db.scalar(select(func.count()).select_from(Order)) == 1
        listing = await db.get(Listing, item.id)
        assert listing is not None
        assert (listing.quantity_available, listing.status) == (0, "reserved")
        statuses = sorted(await db.scalars(select(Offer.status).where(Offer.listing_id == item.id)))
        assert statuses == ["accepted", "expired"]


@pytest.mark.parametrize("round_", range(5))
async def test_partial_stock_race_rechecks_quantity_under_the_lock(round_: int) -> None:
    """3 animals, two offers for 2 each: the loser's offer is still open when it gets the lock,
    so the accept procedure's stock re-check (SPEC §5 step 2) rejects it and expires it."""
    seller, a, b = await h.member(), await h.member(), await h.member()
    item = await h.listing(seller, quantity=3, quantity_available=3)
    offer_a = await h.offer(item, a, quantity=2)
    offer_b = await h.offer(item, b, quantity=2)

    results = await asyncio.gather(_accept(offer_a.id, seller), _accept(offer_b.id, seller))

    assert sorted(results) == ["409:listing_unavailable", "ok"]
    async with get_sessionmaker()() as db:
        assert await db.scalar(select(func.count()).select_from(Order)) == 1
        listing = await db.get(Listing, item.id)
        assert listing is not None
        assert (listing.quantity_available, listing.status) == (1, "published")
        statuses = sorted(await db.scalars(select(Offer.status).where(Offer.listing_id == item.id)))
        assert statuses == ["accepted", "expired"]


async def test_concurrent_accepts_with_enough_stock_both_succeed() -> None:
    seller, a, b = await h.member(), await h.member(), await h.member()
    item = await h.listing(seller, quantity=2, quantity_available=2)
    offer_a = await h.offer(item, a, quantity=1)
    offer_b = await h.offer(item, b, quantity=1)

    results = await asyncio.gather(_accept(offer_a.id, seller), _accept(offer_b.id, seller))

    assert results == ["ok", "ok"]
    listing = await h.fetch(Listing, item.id)
    assert (listing.quantity_available, listing.status) == (0, "reserved")
