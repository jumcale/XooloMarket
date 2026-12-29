"""Database constraints reject bad data even if a service forgets to check (defense in depth)."""

from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DeliveryRequest, Listing, Order, Review, User
from tests.factories import make_listing, make_offer, make_order, make_user


async def expect_violation(
    db: AsyncSession, constraint: str, *objs: object, stmt: Any = None
) -> None:
    """Add `objs` (or run `stmt`) inside a savepoint and assert the named constraint rejects it.

    Objects are added inside the savepoint because begin_nested() flushes pending state first.
    The outer test transaction stays usable afterwards."""
    with pytest.raises(IntegrityError) as excinfo:
        async with db.begin_nested():
            db.add_all(objs)
            if stmt is not None:
                await db.execute(stmt)
            await db.flush()
    assert constraint in str(excinfo.value.orig), str(excinfo.value.orig)
    for obj in objs:
        if obj in db:
            db.expunge(obj)


def listing_row(seller: User, **overrides: Any) -> Listing:
    fields: dict[str, Any] = {
        "marketplace_id": "XLM-GOAT-999999",
        "seller_id": seller.id,
        "seller_name_snapshot": seller.full_name,
        "seller_type": "trader",
        "title": "Ri",
        "species": "goat",
        "sex": "mixed",
        "purpose": "meat",
        "quantity": 1,
        "quantity_available": 1,
        "price": Decimal("10.00"),
        "currency": "USD",
        "price_type": "fixed",
        "region": "togdheer",
        "district": "burao",
    }
    return Listing(**(fields | overrides))


# --- listings ---------------------------------------------------------------------------------


async def test_negative_price_rejected(db: AsyncSession) -> None:
    listing = await make_listing(db, await make_user(db))
    stmt = text("UPDATE listings SET price = -1 WHERE id = :id").bindparams(id=listing.id)
    await expect_violation(db, "ck_listings_price_positive", stmt=stmt)


async def test_zero_price_rejected(db: AsyncSession) -> None:
    seller = await make_user(db)
    row = listing_row(seller, price=Decimal("0"))
    await expect_violation(db, "ck_listings_price_positive", row)


async def test_quantity_available_above_quantity_rejected(db: AsyncSession) -> None:
    seller = await make_user(db)
    row = listing_row(seller, quantity=3, quantity_available=4)
    await expect_violation(db, "ck_listings_quantity_available_range", row)


async def test_negative_quantity_available_rejected(db: AsyncSession) -> None:
    seller = await make_user(db)
    row = listing_row(seller, quantity=3, quantity_available=-1)
    await expect_violation(db, "ck_listings_quantity_available_range", row)


async def test_unknown_species_rejected(db: AsyncSession) -> None:
    seller = await make_user(db)
    await expect_violation(db, "ck_listings_species_valid", listing_row(seller, species="horse"))


async def test_description_over_3000_chars_rejected(db: AsyncSession) -> None:
    seller = await make_user(db)
    row = listing_row(seller, description="x" * 3001)
    await expect_violation(db, "ck_listings_description_length", row)


async def test_video_url_must_be_https(db: AsyncSession) -> None:
    seller = await make_user(db)
    row = listing_row(seller, video_url="javascript:alert(1)")
    await expect_violation(db, "ck_listings_video_url_https", row)


async def test_search_vector_is_generated_and_searchable(db: AsyncSession) -> None:
    seller = await make_user(db)
    listing = await make_listing(
        db, seller, title="Hasha geela caano badan", breed="Siifdaar", district="erigavo"
    )
    query = func.websearch_to_tsquery("simple", "siifdaar geela")
    hits = await db.scalar(
        select(func.count())
        .select_from(Listing)
        .where(Listing.id == listing.id, Listing.search_vector.op("@@")(query))
    )
    assert hits == 1


# --- offers -----------------------------------------------------------------------------------


async def test_second_open_offer_by_same_buyer_rejected(db: AsyncSession) -> None:
    seller, buyer = await make_user(db), await make_user(db)
    listing = await make_listing(db, seller)
    await make_offer(db, listing, buyer)
    with pytest.raises(IntegrityError) as excinfo:
        async with db.begin_nested():
            await make_offer(db, listing, buyer, status="countered")
    assert "uq_offers_one_open_per_buyer" in str(excinfo.value.orig)


async def test_new_offer_allowed_once_previous_is_closed(db: AsyncSession) -> None:
    seller, buyer = await make_user(db), await make_user(db)
    listing = await make_listing(db, seller)
    first = await make_offer(db, listing, buyer)
    first.status = "rejected"
    await db.flush()
    await make_offer(db, listing, buyer)  # does not raise


async def test_other_buyers_can_each_have_an_open_offer(db: AsyncSession) -> None:
    seller, a, b = await make_user(db), await make_user(db), await make_user(db)
    listing = await make_listing(db, seller)
    await make_offer(db, listing, a)
    await make_offer(db, listing, b)  # does not raise


async def test_offer_on_own_listing_rejected(db: AsyncSession) -> None:
    seller = await make_user(db)
    listing = await make_listing(db, seller)
    with pytest.raises(IntegrityError) as excinfo:
        async with db.begin_nested():
            await make_offer(db, listing, seller)
    assert "ck_offers_not_own_listing" in str(excinfo.value.orig)


async def test_offer_amount_over_cap_rejected(db: AsyncSession) -> None:
    seller, buyer = await make_user(db), await make_user(db)
    listing = await make_listing(db, seller)
    with pytest.raises(IntegrityError) as excinfo:
        async with db.begin_nested():
            await make_offer(db, listing, buyer, amount=Decimal("1000000000.01"))
    assert "ck_offers_amount_range" in str(excinfo.value.orig)


# --- orders and delivery ----------------------------------------------------------------------


async def test_order_commission_and_payout_must_sum_to_amount(db: AsyncSession) -> None:
    seller, buyer = await make_user(db), await make_user(db)
    offer = await make_offer(db, await make_listing(db, seller), buyer)
    with pytest.raises(IntegrityError) as excinfo:
        async with db.begin_nested():
            await make_order(db, offer, seller_payout=Decimal("130.00"))
    assert "ck_orders_payout_sums" in str(excinfo.value.orig)


async def test_one_order_per_offer(db: AsyncSession) -> None:
    seller, buyer = await make_user(db), await make_user(db)
    offer = await make_offer(db, await make_listing(db, seller), buyer)
    await make_order(db, offer)
    with pytest.raises(IntegrityError) as excinfo:
        async with db.begin_nested():
            await make_order(db, offer)
    assert "uq_orders_offer_id" in str(excinfo.value.orig)


async def test_one_active_delivery_request_per_order(db: AsyncSession) -> None:
    seller, buyer = await make_user(db), await make_user(db)
    order: Order = await make_order(db, await make_offer(db, await make_listing(db, seller), buyer))

    def request() -> DeliveryRequest:
        return DeliveryRequest(
            order_id=order.id, pickup_area="Burao market", pickup_region="togdheer",
            destination="Hargeisa", currency="USD",
        )  # fmt: skip

    first = request()
    db.add(first)
    await db.flush()
    await expect_violation(db, "uq_delivery_requests_active_order", request())

    first.status = "cancelled"
    await db.flush()
    db.add(request())
    await db.flush()  # a new request is allowed once the previous one is cancelled


async def test_transporter_service_areas_must_be_regions(db: AsyncSession) -> None:
    user = await make_user(db)
    stmt = text(
        "INSERT INTO transporter_profiles"
        " (user_id, business_name, owner_name, phone, service_areas)"
        " VALUES (:uid, 'T', 'O', '252634000300', ARRAY['mogadishu']::varchar[])"
    ).bindparams(uid=user.id)
    await expect_violation(db, "ck_transporter_profiles_service_areas_valid", stmt=stmt)


# --- users and reviews ------------------------------------------------------------------------


async def test_email_must_be_lowercase(db: AsyncSession) -> None:
    row = User(email="Upper@Example.test", password_hash="x", full_name="U")
    await expect_violation(db, "ck_users_email_lowercase", row)


async def test_email_unique(db: AsyncSession) -> None:
    await make_user(db, email="same@example.test")
    row = User(email="same@example.test", password_hash="x", full_name="U")
    await expect_violation(db, "uq_users_email", row)


async def test_phone_must_be_digits(db: AsyncSession) -> None:
    row = User(email="p@example.test", password_hash="x", full_name="U", phone="+25263 400")
    await expect_violation(db, "ck_users_phone_digits", row)


async def test_review_rating_out_of_range_rejected(db: AsyncSession) -> None:
    seller, buyer = await make_user(db), await make_user(db)
    listing = await make_listing(db, seller)
    order = await make_order(db, await make_offer(db, listing, buyer))
    review = Review(
        order_id=order.id, listing_id=listing.id, reviewer_id=buyer.id,
        reviewee_id=seller.id, rating=6,
    )  # fmt: skip
    await expect_violation(db, "ck_reviews_rating_range", review)
