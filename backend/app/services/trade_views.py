"""Read models for offers and orders: lists and details shaped for the API, with the actor's
allowed actions computed by the state machines (the UI shows only these, SPEC §8)."""

import uuid
from collections.abc import Iterable, Sequence

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import not_found
from app.integrations.storage import image_urls
from app.models import (
    DeliveryRequest,
    Listing,
    ListingPhoto,
    Offer,
    OfferEvent,
    Order,
    OrderEvent,
    Review,
    User,
)
from app.schemas.trade import (
    ListingRef,
    OfferEventOut,
    OfferOut,
    OrderEventOut,
    OrderOut,
    PartyOut,
    RoleFilter,
)
from app.services import offers as offer_sm
from app.services import orders as order_sm
from app.services import permissions as perm

MAX_LIST = 100


async def _users(db: AsyncSession, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, PartyOut]:
    rows = await db.execute(select(User.id, User.full_name).where(User.id.in_(set(ids))))
    return {uid: PartyOut(id=uid, full_name=name) for uid, name in rows}


async def _listings(db: AsyncSession, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, ListingRef]:
    ids = set(ids)
    first_photo = (
        select(ListingPhoto.storage_key)
        .where(ListingPhoto.listing_id == Listing.id)
        .order_by(ListingPhoto.position)
        .limit(1)
        .correlate(Listing)
        .scalar_subquery()
    )
    rows = await db.execute(
        select(
            Listing.id, Listing.marketplace_id, Listing.title, Listing.species, first_photo
        ).where(Listing.id.in_(ids))
    )
    return {
        lid: ListingRef(
            id=lid,
            marketplace_id=mid,
            title=title,
            species=species,
            thumb_url=image_urls(photo)[1] if photo else None,
        )
        for lid, mid, title, species, photo in rows
    }


# --- offers -----------------------------------------------------------------------------------


async def _offers_out(db: AsyncSession, actor: User, offers: Sequence[Offer]) -> list[OfferOut]:
    if not offers:
        return []
    users = await _users(db, [o.buyer_id for o in offers] + [o.seller_id for o in offers])
    listings = await _listings(db, [o.listing_id for o in offers])
    events: dict[uuid.UUID, list[OfferEventOut]] = {o.id: [] for o in offers}
    for e in await db.scalars(
        select(OfferEvent).where(OfferEvent.offer_id.in_(events)).order_by(OfferEvent.seq)
    ):
        events[e.offer_id].append(
            OfferEventOut(
                action=e.action, actor_id=e.actor_id, amount=e.amount, created_at=e.created_at
            )
        )
    return [
        OfferOut(
            id=o.id,
            listing=listings[o.listing_id],
            buyer=users[o.buyer_id],
            seller=users[o.seller_id],
            amount=o.amount,
            quantity=o.quantity,
            currency=o.currency,
            message=o.message,
            desired_date=o.desired_date,
            delivery_required=o.delivery_required,
            status=o.status,
            counter_amount=o.counter_amount,
            order_id=o.order_id,
            created_at=o.created_at,
            updated_at=o.updated_at,
            events=events[o.id],
            allowed_actions=offer_sm.allowed_actions(actor, o),
        )
        for o in offers
    ]


async def get_offer(db: AsyncSession, actor: User, offer_id: uuid.UUID) -> OfferOut:
    offer = await db.get(Offer, offer_id, populate_existing=True)
    if offer is None or not perm.can_read_offer(actor, offer):
        raise not_found("offer_not_found")
    return (await _offers_out(db, actor, [offer]))[0]


def _role_filter(stmt: Select[Offer], actor: User, role: RoleFilter | None) -> Select[Offer]:
    if role == "buyer":
        return stmt.where(Offer.buyer_id == actor.id)
    if role == "seller":
        return stmt.where(Offer.seller_id == actor.id)
    return stmt.where((Offer.buyer_id == actor.id) | (Offer.seller_id == actor.id))


async def my_offers(
    db: AsyncSession, actor: User, role: RoleFilter | None, status: str | None
) -> list[OfferOut]:
    stmt = _role_filter(select(Offer), actor, role)
    if status:
        stmt = stmt.where(Offer.status == status)
    offers = list(await db.scalars(stmt.order_by(Offer.created_at.desc()).limit(MAX_LIST)))
    return await _offers_out(db, actor, offers)


# --- orders -----------------------------------------------------------------------------------


async def _orders_out(db: AsyncSession, actor: User, orders: Sequence[Order]) -> list[OrderOut]:
    if not orders:
        return []
    ids = [o.id for o in orders]
    users = await _users(db, [o.buyer_id for o in orders] + [o.seller_id for o in orders])
    listings = await _listings(db, [o.listing_id for o in orders])
    active = set(
        await db.scalars(
            select(DeliveryRequest.order_id).where(
                DeliveryRequest.order_id.in_(ids),
                DeliveryRequest.status.in_(order_sm.ACTIVE_DELIVERY),
            )
        )
    )
    reviewed = set(await db.scalars(select(Review.order_id).where(Review.order_id.in_(ids))))
    events: dict[uuid.UUID, list[OrderEventOut]] = {i: [] for i in ids}
    for e in await db.scalars(
        select(OrderEvent).where(OrderEvent.order_id.in_(ids)).order_by(OrderEvent.seq)
    ):
        events[e.order_id].append(
            OrderEventOut(
                from_status=e.from_status,
                to_status=e.to_status,
                actor_id=e.actor_id,
                note=e.note,
                created_at=e.created_at,
            )
        )
    return [
        OrderOut(
            id=o.id,
            order_number=o.order_number,
            listing=listings[o.listing_id],
            buyer=users[o.buyer_id],
            seller=users[o.seller_id],
            quantity=o.quantity,
            amount=o.amount,
            currency=o.currency,
            delivery_required=o.delivery_required,
            status=o.status,
            payment_status=o.payment_status,
            payment_method=o.payment_method,
            payment_provider=o.payment_provider,
            commission_rate=o.commission_rate,
            commission_amount=o.commission_amount,
            seller_payout=o.seller_payout,
            has_active_delivery=o.id in active,
            reviewed=o.id in reviewed,
            created_at=o.created_at,
            updated_at=o.updated_at,
            events=events[o.id],
            allowed_actions=order_sm.allowed_actions(actor, o, o.id in active),
        )
        for o in orders
    ]


async def get_order(db: AsyncSession, actor: User, order_id: uuid.UUID) -> OrderOut:
    order = await db.get(Order, order_id, populate_existing=True)
    if order is None or not perm.can_read_order(actor, order):
        raise not_found("order_not_found")
    return (await _orders_out(db, actor, [order]))[0]


async def my_orders(
    db: AsyncSession, actor: User, role: RoleFilter | None, status: str | None
) -> list[OrderOut]:
    stmt = select(Order)
    if role == "buyer":
        stmt = stmt.where(Order.buyer_id == actor.id)
    elif role == "seller":
        stmt = stmt.where(Order.seller_id == actor.id)
    else:
        stmt = stmt.where((Order.buyer_id == actor.id) | (Order.seller_id == actor.id))
    if status:
        stmt = stmt.where(Order.status == status)
    orders = list(await db.scalars(stmt.order_by(Order.created_at.desc()).limit(MAX_LIST)))
    return await _orders_out(db, actor, orders)
