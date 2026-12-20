"""Minimal row builders for model-level tests. Services (Prompt 4+) get their own fixtures."""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Listing, Offer, Order, User


async def make_user(db: AsyncSession, **overrides: Any) -> User:
    n = uuid.uuid4().hex[:8]
    fields: dict[str, Any] = {
        "email": f"user-{n}@example.test",
        "password_hash": "not-a-real-hash",
        "full_name": f"User {n}",
    }
    user = User(**(fields | overrides))
    db.add(user)
    await db.flush()
    return user


async def make_listing(db: AsyncSession, seller: User, **overrides: Any) -> Listing:
    fields: dict[str, Any] = {
        "marketplace_id": f"XLM-GOAT-{uuid.uuid4().int % 10**9:09d}",
        "seller_id": seller.id,
        "seller_name_snapshot": seller.full_name,
        "seller_type": "trader",
        "title": "Ri adhi",
        "species": "goat",
        "sex": "mixed",
        "purpose": "meat",
        "quantity": 5,
        "quantity_available": 5,
        "price": Decimal("70.00"),
        "currency": "USD",
        "price_type": "negotiable",
        "region": "togdheer",
        "district": "burao",
        "status": "published",
    }
    listing = Listing(**(fields | overrides))
    db.add(listing)
    await db.flush()
    return listing


async def make_offer(db: AsyncSession, listing: Listing, buyer: User, **overrides: Any) -> Offer:
    fields: dict[str, Any] = {
        "listing_id": listing.id,
        "buyer_id": buyer.id,
        "seller_id": listing.seller_id,
        "amount": Decimal("140.00"),
        "quantity": 2,
        "currency": listing.currency,
    }
    offer = Offer(**(fields | overrides))
    db.add(offer)
    await db.flush()
    return offer


async def make_order(db: AsyncSession, offer: Offer, **overrides: Any) -> Order:
    fields: dict[str, Any] = {
        "order_number": f"XM-20261220-{uuid.uuid4().hex[:6].upper()}",
        "offer_id": offer.id,
        "listing_id": offer.listing_id,
        "buyer_id": offer.buyer_id,
        "seller_id": offer.seller_id,
        "listing_title": "Ri adhi",
        "species": "goat",
        "quantity": offer.quantity,
        "amount": offer.amount,
        "currency": offer.currency,
        "commission_amount": Decimal("7.00"),
        "seller_payout": Decimal("133.00"),
    }
    order = Order(**(fields | overrides))
    db.add(order)
    await db.flush()
    return order
