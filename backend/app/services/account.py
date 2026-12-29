"""Account deletion (SPEC §6, PLAN A1). Orders and reviews are kept for the counterparty."""

from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import (
    DeliveryRequest,
    Favorite,
    Listing,
    Notification,
    Offer,
    OfferEvent,
    Order,
    OrderEvent,
    SellerContact,
    TransporterProfile,
    User,
)
from app.models.enums import (
    OPEN_OFFER_STATUSES,
    DeliveryStatus,
    ListingStatus,
    OfferStatus,
    OrderStatus,
)
from app.schemas.user import MeUpdate
from app.services.auth import revoke_all_for_user
from app.services.db_helpers import lock
from app.services.listings import expire_open_offers
from app.services.notifications import notify
from app.services.orders import _return_stock

S = OrderStatus
# SPEC §6 blocks on payment_confirmed…received; PLAN A1 adds disputed.
BLOCKING_ORDERS = (
    S.payment_confirmed,
    S.transport_requested,
    S.collected,
    S.in_transit,
    S.delivered,
    S.received,
    S.disputed,
)
BUSY_DELIVERIES = tuple(
    s.value for s in DeliveryStatus if s not in (DeliveryStatus.cancelled, DeliveryStatus.confirmed)
)
OPEN_LISTINGS = (
    ListingStatus.draft,
    ListingStatus.pending_review,
    ListingStatus.published,
    ListingStatus.reserved,
)


async def update_profile(db: AsyncSession, actor: User, data: MeUpdate) -> User:
    """Change one's own profile. A new phone number has not been checked by an admin yet, so its
    verification flag is cleared."""
    if data.full_name is not None:
        actor.full_name = data.full_name
    if data.preferred_lang is not None:
        actor.preferred_lang = data.preferred_lang.value
    if "phone" in data.model_fields_set and data.phone != actor.phone:
        actor.phone = data.phone
        actor.phone_verified = False
    await db.commit()
    return actor


async def delete_account(db: AsyncSession, actor: User) -> None:
    user = await lock(db, User, actor.id)
    if user is None or user.deleted_at is not None:
        return

    blocking = await db.scalar(
        select(Order.id)
        .where(
            (Order.buyer_id == user.id) | (Order.seller_id == user.id),
            Order.status.in_([s.value for s in BLOCKING_ORDERS]),
        )
        .limit(1)
    )
    if blocking is not None:
        raise AppError("active_orders", "Finish or resolve your active orders first", 409)

    profile = await db.scalar(
        select(TransporterProfile).where(TransporterProfile.user_id == user.id)
    )
    if profile is not None:
        busy = await db.scalar(
            select(DeliveryRequest.id)
            .where(
                DeliveryRequest.transporter_profile_id == profile.id,
                DeliveryRequest.status.in_(BUSY_DELIVERIES),
            )
            .limit(1)
        )
        if busy is not None:
            raise AppError("active_deliveries", "Finish your transport jobs first", 409)
        profile.active = False

    # Unpaid orders are cancelled, returning their animals (listing before order, rule 6).
    for order in await db.scalars(
        select(Order).where(
            (Order.buyer_id == user.id) | (Order.seller_id == user.id),
            Order.status == S.created,
        )
    ):
        listing = await lock(db, Listing, order.listing_id)
        order = await lock(db, Order, order.id) or order
        if listing is not None:
            _return_stock(listing, order)
        db.add(
            OrderEvent(
                order_id=order.id,
                actor_id=user.id,
                from_status=order.status,
                to_status=S.cancelled.value,
                note="account_deleted",
            )
        )
        order.status = S.cancelled.value
        other = order.seller_id if order.buyer_id == user.id else order.buyer_id
        notify(
            db,
            other,
            "order_cancelled",
            f"/orders?id={order.id}",
            order_number=order.order_number,
            listing_title=order.listing_title,
        )

    # Their listings stop: offers on them expire, then the listings expire.
    listings = list(await db.scalars(select(Listing).where(Listing.seller_id == user.id)))
    for listing in listings:
        listing = await lock(db, Listing, listing.id) or listing
        await expire_open_offers(db, listing, reason="seller_left")
        if listing.status in OPEN_LISTINGS:
            listing.status = ListingStatus.expired.value
    if listings:
        await db.execute(
            delete(SellerContact).where(SellerContact.listing_id.in_([x.id for x in listings]))
        )

    # Their own open offers are withdrawn.
    for offer in await db.scalars(
        select(Offer)
        .where(Offer.buyer_id == user.id, Offer.status.in_(OPEN_OFFER_STATUSES))
        .with_for_update()
    ):
        offer.status = OfferStatus.withdrawn.value
        db.add(
            OfferEvent(offer_id=offer.id, actor_id=user.id, action="withdraw", amount=offer.amount)
        )

    await db.execute(delete(Favorite).where(Favorite.user_id == user.id))
    await db.execute(delete(Notification).where(Notification.user_id == user.id))

    # Anonymize. Name snapshots on old orders/listings stay as historical records.
    user.email = f"deleted+{user.id}@invalid"
    user.full_name = "Deleted user"
    user.phone = None
    user.password_hash = "!deleted"  # noqa: S105 - not a hash, so no password ever matches
    user.is_active = False
    user.deleted_at = datetime.now(UTC)
    user.phone_verified = user.identity_verified = user.business_verified = False
    await revoke_all_for_user(db, user.id)
    await db.commit()
