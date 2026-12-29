"""Offer and order endpoints, plus the signed-in user's lists under /me."""

import uuid

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.models.enums import OfferStatus, OrderStatus
from app.schemas.listing import ListingCard, MyListing
from app.schemas.trade import OfferActionIn, OfferOut, OrderActionIn, OrderOut, RoleFilter
from app.services import listings as listing_svc
from app.services import offers as offer_svc
from app.services import orders as order_svc
from app.services import trade_views

router = APIRouter(tags=["offers & orders"])


@router.post("/offers/{offer_id}/actions")
async def offer_action(
    offer_id: uuid.UUID, body: OfferActionIn, db: DbSession, user: CurrentUser
) -> OfferOut:
    await offer_svc.act(db, user, offer_id, body.action, body.counter_amount)
    return await trade_views.get_offer(db, user, offer_id)


@router.get("/offers/{offer_id}")
async def get_offer(offer_id: uuid.UUID, db: DbSession, user: CurrentUser) -> OfferOut:
    return await trade_views.get_offer(db, user, offer_id)


@router.get("/orders/{order_id}")
async def get_order(order_id: uuid.UUID, db: DbSession, user: CurrentUser) -> OrderOut:
    return await trade_views.get_order(db, user, order_id)


@router.post("/orders/{order_id}/actions")
async def order_action(
    order_id: uuid.UUID, body: OrderActionIn, db: DbSession, user: CurrentUser
) -> OrderOut:
    await order_svc.act(db, user, order_id, body.action, body.note, body.review)
    return await trade_views.get_order(db, user, order_id)


@router.get("/me/offers")
async def my_offers(
    db: DbSession,
    user: CurrentUser,
    role: RoleFilter | None = None,
    status: OfferStatus | None = None,
) -> list[OfferOut]:
    return await trade_views.my_offers(db, user, role, status)


@router.get("/me/orders")
async def my_orders(
    db: DbSession,
    user: CurrentUser,
    role: RoleFilter | None = None,
    status: OrderStatus | None = None,
) -> list[OrderOut]:
    return await trade_views.my_orders(db, user, role, status)


@router.get("/me/listings")
async def my_listings(db: DbSession, user: CurrentUser) -> list[MyListing]:
    return await listing_svc.mine(db, user)


@router.get("/me/favorites")
async def my_favorites(db: DbSession, user: CurrentUser) -> list[ListingCard]:
    return await listing_svc.favorites(db, user)
