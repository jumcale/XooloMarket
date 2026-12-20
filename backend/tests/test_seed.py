from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.models import Base, DeliveryRequest, Listing, Offer, Order
from app.seed import ORDERS, SeedRefusedError, seed

PASSWORD = "seed-test-password"


@pytest.fixture
def seed_settings(tmp_path: Path) -> Settings:
    return get_settings().model_copy(update={"media_root": str(tmp_path)})


async def _row_counts(db: AsyncSession) -> dict[str, int]:
    counts = {}
    for table in Base.metadata.sorted_tables:
        counts[table.name] = int(await db.scalar(select(func.count()).select_from(table)) or 0)
    return counts


async def test_seed_twice_creates_no_duplicates(db: AsyncSession, seed_settings: Settings) -> None:
    first = await seed(db, seed_settings, PASSWORD)
    after_first = await _row_counts(db)

    second = await seed(db, seed_settings, PASSWORD)
    after_second = await _row_counts(db)

    assert first.created["users"] == 9  # 1 admin + 8 users (SPEC §9)
    assert first.created["listings"] == 24
    assert first.created["procurement_requests"] == 3
    assert second.created == {}
    assert second.users_created == []
    assert after_second == after_first


async def test_seed_covers_spec_requirements(db: AsyncSession, seed_settings: Settings) -> None:
    await seed(db, seed_settings, PASSWORD)

    regions = set(await db.scalars(select(Listing.region).distinct()))
    species = set(await db.scalars(select(Listing.species).distinct()))
    assert len(regions) == 6 and len(species) == 4
    assert await db.scalar(select(func.count()).where(Listing.featured)) == 4

    offer_statuses = set(await db.scalars(select(Offer.status).distinct()))
    assert offer_statuses == {
        "pending",
        "countered",
        "accepted",
        "rejected",
        "withdrawn",
        "expired",
    }

    order_statuses = set(await db.scalars(select(Order.status).distinct()))
    assert order_statuses == {s.status.value for s in ORDERS}
    assert "payment_initiated" not in order_statuses  # transient only (PLAN D1)

    delivery_statuses = set(await db.scalars(select(DeliveryRequest.status).distinct()))
    assert len(delivery_statuses) == 9  # every DeliveryStatus

    contacts = await db.scalar(text("SELECT count(*) FROM seller_contacts"))
    assert contacts == 24


async def test_seed_respects_stock_and_money_invariants(
    db: AsyncSession, seed_settings: Settings
) -> None:
    await seed(db, seed_settings, PASSWORD)

    mismatched = await db.scalar(
        text(
            """
            SELECT count(*) FROM listings l
            WHERE l.quantity_available <> l.quantity - COALESCE((
                SELECT sum(o.quantity) FROM orders o
                WHERE o.listing_id = l.id AND o.status <> 'cancelled'), 0)
            """
        )
    )
    assert mismatched == 0

    sold_out_but_published = await db.scalar(
        text("SELECT count(*) FROM listings WHERE quantity_available = 0 AND status = 'published'")
    )
    assert sold_out_but_published == 0

    # Each order links back from its accepted offer.
    unlinked = await db.scalar(
        text(
            "SELECT count(*) FROM orders o JOIN offers f ON f.id = o.offer_id "
            "WHERE f.order_id IS DISTINCT FROM o.id OR f.status <> 'accepted'"
        )
    )
    assert unlinked == 0

    # Contact stays private: unpaid orders never carry demo payment fields.
    bad_payment = await db.scalar(
        text(
            "SELECT count(*) FROM orders WHERE status IN ('created', 'cancelled') "
            "AND payment_status <> 'pending'"
        )
    )
    assert bad_payment == 0


async def test_seed_writes_photos_and_thumbnails(db: AsyncSession, seed_settings: Settings) -> None:
    await seed(db, seed_settings, PASSWORD)
    media = Path(seed_settings.media_root) / "seed"
    assert (media / "camel-1.webp").is_file()
    assert (media / "camel-1_thumb.webp").is_file()


async def test_seed_refuses_production(db: AsyncSession, seed_settings: Settings) -> None:
    prod = seed_settings.model_copy(update={"env": "production"})
    with pytest.raises(SeedRefusedError):
        await seed(db, prod, PASSWORD)
    assert await db.scalar(select(func.count()).select_from(Listing)) == 0
