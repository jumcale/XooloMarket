"""Offers: creation rules and the offer state machine (SPEC §5).

Decision order for an action, so responses never leak more than the actor may know:
    1. not a party and not admin        -> 404 (SPEC §4)
    2. no transition for (status, action) -> 409 invalid_transition
    3. transition exists, wrong actor    -> 403 not_your_action
"""

import uuid
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.core.ratelimit import enforce
from app.lib.ids import business_today, order_number
from app.lib.money import split_commission
from app.models import Listing, Offer, OfferEvent, Order, OrderEvent, SellerContact, User
from app.models.enums import ListingStatus, OfferStatus, OrderStatus, PriceType
from app.schemas.trade import OfferActionName, OfferCreate
from app.services import permissions as perm
from app.services.db_helpers import lock
from app.services.listings import expire_open_offers
from app.services.notifications import notify
from app.services.side_effects import AfterCommit

OFFER_LIMIT = "20/hour"  # per user (PLAN A4)


class Party(StrEnum):
    buyer = "buyer"
    seller = "seller"


@dataclass(frozen=True)
class Transition:
    actor: Party
    to: OfferStatus


# The one transition table (SPEC §5).
TRANSITIONS: dict[tuple[OfferStatus, str], Transition] = {
    (OfferStatus.pending, "accept"): Transition(Party.seller, OfferStatus.accepted),
    (OfferStatus.pending, "reject"): Transition(Party.seller, OfferStatus.rejected),
    (OfferStatus.pending, "counter"): Transition(Party.seller, OfferStatus.countered),
    (OfferStatus.pending, "withdraw"): Transition(Party.buyer, OfferStatus.withdrawn),
    (OfferStatus.countered, "accept"): Transition(Party.buyer, OfferStatus.accepted),
    (OfferStatus.countered, "reject"): Transition(Party.buyer, OfferStatus.rejected),
    (OfferStatus.countered, "withdraw_counter"): Transition(Party.seller, OfferStatus.pending),
}


def party_of(actor: User | None, offer: Offer) -> Party | None:
    if perm.is_member(actor) and actor is not None:
        if actor.id == offer.buyer_id:
            return Party.buyer
        if actor.id == offer.seller_id:
            return Party.seller
    return None


def allowed_actions(actor: User | None, offer: Offer) -> list[OfferActionName]:
    party = party_of(actor, offer)
    return [
        action  # type: ignore[misc]
        for (status, action), t in TRANSITIONS.items()
        if status == offer.status and t.actor == party
    ]


# --- create -----------------------------------------------------------------------------------


async def create(
    db: AsyncSession, actor: User, listing_id: uuid.UUID, data: OfferCreate
) -> uuid.UUID:
    listing = await db.get(Listing, listing_id)
    if listing is None or not perm.can_read_listing(actor, listing):
        raise not_found("listing_not_found")
    perm.ensure_allowed(perm.can_create_offer(actor, listing), "own_listing")
    enforce(OFFER_LIMIT, "offer", str(actor.id))

    listing = await lock(db, Listing, listing_id) or listing
    if listing.status != ListingStatus.published:
        raise AppError("listing_unavailable", "This listing is not accepting offers", 409)
    if data.quantity > listing.quantity_available:
        raise AppError(
            "quantity_unavailable",
            "Not enough animals available",
            409,
            {"available": listing.quantity_available},
        )
    if listing.price_type == PriceType.fixed and data.amount != listing.price * data.quantity:
        raise AppError(
            "fixed_price",
            "Fixed-price listings need price x quantity",
            422,
            {"expected": str(listing.price * data.quantity)},
        )
    if data.desired_date is not None and data.desired_date < business_today().date():
        raise AppError("invalid_date", "The desired date can't be in the past", 422)

    offer = Offer(
        listing_id=listing.id,
        buyer_id=actor.id,
        seller_id=listing.seller_id,  # from the listing, never from the request (rule 1)
        amount=data.amount,
        quantity=data.quantity,
        currency=listing.currency,
        message=data.message,
        desired_date=data.desired_date,
        delivery_required=data.delivery_required,
    )
    db.add(offer)
    try:
        await db.flush()
    except IntegrityError as exc:  # the partial unique index (SPEC §2)
        await db.rollback()
        raise AppError(
            "duplicate_offer", "You already have an open offer on this listing", 409
        ) from exc
    db.add(OfferEvent(offer_id=offer.id, actor_id=actor.id, action="create", amount=offer.amount))
    notify(
        db,
        listing.seller_id,
        "offer_received",
        f"/offers?id={offer.id}",
        listing_title=listing.title,
        amount=offer.amount,
        currency=offer.currency,
    )

    effects = AfterCommit()
    effects.whatsapp(
        await _seller_phone(db, listing.id),
        "offer_received",
        title=listing.title,
        amount=offer.amount,
        currency=offer.currency,
    )
    await db.commit()
    await effects.run()
    return offer.id


async def _seller_phone(db: AsyncSession, listing_id: uuid.UUID) -> str | None:
    return await db.scalar(
        select(SellerContact.phone).where(SellerContact.listing_id == listing_id)
    )


# --- actions ----------------------------------------------------------------------------------


async def act(
    db: AsyncSession,
    actor: User,
    offer_id: uuid.UUID,
    action: OfferActionName,
    counter_amount: Decimal | None = None,
) -> uuid.UUID:
    offer = await db.get(Offer, offer_id)
    if offer is None or not perm.can_read_offer(actor, offer):
        raise not_found("offer_not_found")

    # Lock in the global order: listing, then offer (CLAUDE.md rule 6). Re-read under the lock.
    listing = await lock(db, Listing, offer.listing_id)
    offer = await lock(db, Offer, offer_id)
    if listing is None or offer is None:  # pragma: no cover - FKs
        raise not_found("offer_not_found")

    transition = TRANSITIONS.get((OfferStatus(offer.status), action))
    if transition is None:
        raise AppError(
            "invalid_transition",
            "This action isn't allowed in the current status",
            409,
            {"status": offer.status, "action": action},
        )
    if party_of(actor, offer) != transition.actor:
        raise AppError("not_your_action", "Only the other party can do this", 403)

    effects = AfterCommit()
    if action == "accept":
        await _accept(db, actor, listing, offer, effects)
    elif action == "counter":
        if counter_amount is None:
            raise AppError("counter_amount_required", "Enter a counter amount", 422)
        offer.status = transition.to.value
        offer.counter_amount = counter_amount
        _event(db, offer, actor, "counter", counter_amount)
        notify(
            db,
            offer.buyer_id,
            "offer_countered",
            f"/offers?id={offer.id}",
            listing_title=listing.title,
            amount=counter_amount,
            currency=offer.currency,
        )
    elif action == "withdraw_counter":
        offer.status = transition.to.value  # back to pending at the original amount
        offer.counter_amount = None
        _event(db, offer, actor, "withdraw_counter", offer.amount)
        notify(
            db,
            offer.buyer_id,
            "counter_withdrawn",
            f"/offers?id={offer.id}",
            listing_title=listing.title,
        )
    else:  # reject, withdraw
        offer.status = transition.to.value
        _event(db, offer, actor, action, None)
        other = offer.seller_id if transition.actor == Party.buyer else offer.buyer_id
        notify(
            db,
            other,
            f"offer_{transition.to.value}",
            f"/offers?id={offer.id}",
            listing_title=listing.title,
        )

    await db.commit()
    await effects.run()
    return offer.id


def _event(
    db: AsyncSession, offer: Offer, actor: User | None, action: str, amount: Decimal | None
) -> None:
    db.add(
        OfferEvent(
            offer_id=offer.id, actor_id=actor.id if actor else None, action=action, amount=amount
        )
    )


async def _accept(
    db: AsyncSession, actor: User, listing: Listing, offer: Offer, effects: AfterCommit
) -> None:
    """SPEC §5 accept procedure. Locks are already held (listing, then offer)."""
    if listing.status != ListingStatus.published or listing.quantity_available < offer.quantity:
        # Step 2: the offer can no longer be honoured. Expire it, keep that, and report 409.
        offer.status = OfferStatus.expired.value
        _event(db, offer, None, "expire", offer.amount)
        notify(
            db,
            offer.buyer_id,
            "offer_expired",
            f"/offers?id={offer.id}",
            listing_title=listing.title,
            reason="listing_unavailable",
        )
        await db.commit()
        raise AppError("listing_unavailable", "Not enough animals left to accept this offer", 409)

    agreed = offer.counter_amount if offer.status == OfferStatus.countered else offer.amount
    assert agreed is not None  # noqa: S101 - countered offers always carry a counter_amount
    counter_accepted = offer.status == OfferStatus.countered

    # Step 3: take the stock.
    listing.quantity_available -= offer.quantity
    if listing.quantity_available == 0:
        listing.status = ListingStatus.reserved.value
        await expire_open_offers(db, listing, reason="sold_out", keep=offer.id)

    # Step 4: the order, with server-computed money.
    commission, payout = split_commission(agreed)
    order = Order(
        order_number=order_number(),
        offer_id=offer.id,
        listing_id=listing.id,
        buyer_id=offer.buyer_id,
        seller_id=offer.seller_id,
        listing_title=listing.title,
        species=listing.species,
        quantity=offer.quantity,
        amount=agreed,
        currency=offer.currency,
        delivery_required=offer.delivery_required,
        status=OrderStatus.created.value,
        commission_amount=commission,
        seller_payout=payout,
    )
    for attempt in range(5):  # order numbers are random; retry the rare collision
        try:
            async with db.begin_nested():
                db.add(order)
                await db.flush()
            break
        except IntegrityError:
            if attempt == 4:
                raise
            order.order_number = order_number()

    offer.status = OfferStatus.accepted.value
    offer.order_id = order.id
    _event(db, offer, actor, "accept", agreed)
    db.add(
        OrderEvent(
            order_id=order.id,
            actor_id=actor.id,
            from_status=None,
            to_status=OrderStatus.created.value,
        )
    )

    # Step 5 (after commit): tell the other party.
    link = f"/orders?id={order.id}"
    if counter_accepted:
        notify(
            db,
            offer.seller_id,
            "counter_accepted",
            link,
            listing_title=listing.title,
            amount=agreed,
            currency=offer.currency,
        )
        effects.whatsapp(
            await _seller_phone(db, listing.id),
            "counter_accepted",
            title=listing.title,
            amount=agreed,
            currency=offer.currency,
        )
    else:
        notify(
            db,
            offer.buyer_id,
            "offer_accepted",
            link,
            listing_title=listing.title,
            amount=agreed,
            currency=offer.currency,
        )
