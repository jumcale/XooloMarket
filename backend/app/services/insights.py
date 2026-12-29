"""The user's dashboard, market asking prices and AI listing text."""

import time
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.ratelimit import AI_BURST_LIMIT, enforce
from app.integrations.llm import LLMError, get_llm_client
from app.lib.ids import business_today
from app.models import (
    AiUsage,
    DeliveryRequest,
    Favorite,
    Listing,
    Notification,
    Offer,
    Order,
    TransporterProfile,
    User,
)
from app.models.enums import OfferStatus, OrderStatus
from app.schemas.insights import AiTextIn, AiTextOut, DashboardOut, MarketPriceRow, MarketPricesOut

AI_DAILY_LIMIT = 20  # per user per Somaliland day (SPEC §6, PLAN D7)
MARKET_CACHE_SECONDS = 600  # SPEC §6: cached for 10 minutes
ACTIVE_ORDERS = tuple(
    s.value for s in OrderStatus if s not in (OrderStatus.cancelled, OrderStatus.completed)
)


# --- dashboard ------------------------------------------------------------------------------------


async def dashboard(db: AsyncSession, actor: User) -> DashboardOut:
    """Only the caller's own data (SPEC §6)."""

    async def counts(stmt: Any) -> dict[str, int]:
        return {status: int(n) for status, n in await db.execute(stmt)}

    listings = await counts(
        select(Listing.status, func.count())
        .where(Listing.seller_id == actor.id)
        .group_by(Listing.status)
    )
    open_statuses = [OfferStatus.pending.value, OfferStatus.countered.value]
    offers_received = await db.scalar(
        select(func.count()).where(Offer.seller_id == actor.id, Offer.status.in_(open_statuses))
    )
    offers_sent = await db.scalar(
        select(func.count()).where(Offer.buyer_id == actor.id, Offer.status.in_(open_statuses))
    )
    as_buyer = await counts(
        select(Order.status, func.count()).where(Order.buyer_id == actor.id).group_by(Order.status)
    )
    as_seller = await counts(
        select(Order.status, func.count()).where(Order.seller_id == actor.id).group_by(Order.status)
    )
    # PLAN D4: money is never summed across currencies.
    revenue = {
        currency: total
        for currency, total in await db.execute(
            select(Order.currency, func.sum(Order.seller_payout))
            .where(Order.seller_id == actor.id, Order.status == OrderStatus.completed)
            .group_by(Order.currency)
        )
    }
    favorites = await db.scalar(select(func.count()).where(Favorite.user_id == actor.id))
    unread = await db.scalar(
        select(func.count()).where(Notification.user_id == actor.id, Notification.read_at.is_(None))
    )
    jobs = None
    profile = await db.scalar(
        select(TransporterProfile).where(TransporterProfile.user_id == actor.id)
    )
    if profile is not None:
        jobs = await counts(
            select(DeliveryRequest.status, func.count())
            .where(DeliveryRequest.transporter_profile_id == profile.id)
            .group_by(DeliveryRequest.status)
        )
    return DashboardOut(
        listings_by_status=listings,
        open_offers_received=int(offers_received or 0),
        open_offers_sent=int(offers_sent or 0),
        orders_as_buyer=as_buyer,
        orders_as_seller=as_seller,
        active_orders=sum(n for s, n in as_buyer.items() if s in ACTIVE_ORDERS)
        + sum(n for s, n in as_seller.items() if s in ACTIVE_ORDERS),
        revenue=revenue,
        favorites=int(favorites or 0),
        unread_notifications=int(unread or 0),
        transport_jobs_by_status=jobs,
    )


# --- market prices --------------------------------------------------------------------------------

_market_cache: dict[tuple[str | None, int], tuple[float, MarketPricesOut]] = {}

_MARKET_SQL = text(
    """
    SELECT species, region, currency,
           to_char(date_trunc('month', created_at AT TIME ZONE 'Africa/Mogadishu'),
                   'YYYY-MM') AS month,
           round(avg(price), 2) AS avg_price, min(price) AS min_price, max(price) AS max_price,
           count(*) AS sample_count
    FROM listings
    WHERE status IN ('published', 'reserved', 'sold')
      AND created_at >= :since
      AND (CAST(:region AS varchar) IS NULL OR region = CAST(:region AS varchar))
    GROUP BY species, region, currency, month
    ORDER BY month DESC, species, region, currency
    """
)


async def market_prices(db: AsyncSession, region: str | None, months: int) -> MarketPricesOut:
    """Asking prices from listings, never sale prices (CLAUDE.md rule 8). Grouped by currency
    too, because USD and SLSH are never mixed (PLAN D4)."""
    key = (region, months)
    cached = _market_cache.get(key)
    if cached and time.monotonic() - cached[0] < MARKET_CACHE_SECONDS:
        return cached[1]
    since = datetime.now(UTC) - timedelta(days=31 * months)
    rows = await db.execute(_MARKET_SQL, {"since": since, "region": region})
    out = MarketPricesOut(
        data_type="asking",
        region=region,
        months=months,
        generated_at=datetime.now(UTC),
        rows=[MarketPriceRow(**dict(r._mapping)) for r in rows],
    )
    _market_cache[key] = (time.monotonic(), out)
    return out


def clear_market_cache() -> None:
    _market_cache.clear()


# --- AI listing text ------------------------------------------------------------------------------


async def _take_quota(db: AsyncSession, user_id: Any) -> bool:
    """Atomically count one use; False once today's limit is reached (PLAN A5)."""
    result = await db.execute(
        text(
            """
            INSERT INTO ai_usage (user_id, day, count) VALUES (:uid, :day, 1)
            ON CONFLICT (user_id, day) DO UPDATE SET count = ai_usage.count + 1, updated_at = now()
            WHERE ai_usage.count < :limit
            RETURNING count
            """
        ),
        {"uid": user_id, "day": business_today().date(), "limit": AI_DAILY_LIMIT},
    )
    taken = result.scalar() is not None
    await db.commit()
    return taken


async def _give_back(db: AsyncSession, user_id: Any) -> None:
    await db.execute(
        text(
            "UPDATE ai_usage SET count = count - 1"
            " WHERE user_id = :uid AND day = :day AND count > 0"
        ),
        {"uid": user_id, "day": business_today().date()},
    )
    await db.commit()


async def ai_listing_text(db: AsyncSession, actor: User, data: AiTextIn) -> AiTextOut:
    client = get_llm_client()
    if client is None:
        raise AppError("ai_unavailable", "The writing assistant is not available", 503)
    enforce(AI_BURST_LIMIT, "ai-text", str(actor.id))
    if not await _take_quota(db, actor.id):
        raise AppError(
            "ai_quota_exceeded",
            "Daily limit for the writing assistant reached",
            429,
            {"limit": AI_DAILY_LIMIT},
        )
    attrs = data.model_dump(exclude={"lang"}, mode="json", exclude_none=True)
    try:
        result = await client.generate_listing_text(attrs, data.lang.value)
    except LLMError as exc:
        await _give_back(db, actor.id)  # failed calls don't use up the quota
        raise AppError(
            "ai_failed", "The writing assistant couldn't write this. Try again.", 502
        ) from exc
    remaining = AI_DAILY_LIMIT - int(
        await db.scalar(
            select(AiUsage.count).where(
                AiUsage.user_id == actor.id, AiUsage.day == business_today().date()
            )
        )
        or 0
    )
    return AiTextOut(**result.model_dump(), remaining_today=remaining)
