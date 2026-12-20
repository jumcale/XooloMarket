"""The order state machine (SPEC §5, PLAN C2/S1/S5).

Decision order for an action:
    1. not buyer, seller or admin                       -> 404
    2. no transition for (status, action)               -> 409 invalid_transition
    3. actor's role can't perform it                    -> 403 not_your_action
    4. seller transport step while a delivery is active -> 409 delivery_active (PLAN C2)

Transport steps by the assigned transporter go through the delivery-request machine (Prompt 5),
which updates the order itself. The admin's resolve_dispute arrives with the admin API (Prompt 5).
"""

import uuid
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.models import DeliveryRequest, Listing, Order, OrderEvent, Review, SellerContact, User
from app.models.enums import DeliveryStatus, ListingStatus, OrderStatus, PaymentStatus
from app.schemas.trade import OrderActionName, ReviewIn
from app.services import permissions as perm
from app.services import transport
from app.services.db_helpers import lock
from app.services.notifications import notify
from app.services.side_effects import AfterCommit


class Role(StrEnum):
    buyer = "buyer"
    seller = "seller"
    admin = "admin"


S = OrderStatus
DISPUTABLE = (
    S.payment_confirmed,
    S.transport_requested,
    S.collected,
    S.in_transit,
    S.delivered,
    S.received,
)
TRANSPORT_STEPS = {"mark_collected", "mark_in_transit", "mark_delivered"}


@dataclass(frozen=True)
class Transition:
    roles: frozenset[Role]
    to: OrderStatus


def _t(to: OrderStatus, *roles: Role) -> Transition:
    return Transition(frozenset(roles), to)


# The one transition table (SPEC §5).
TRANSITIONS: dict[tuple[OrderStatus, str], Transition] = {
    (S.created, "pay_demo"): _t(S.payment_confirmed, Role.buyer),
    (S.payment_confirmed, "mark_collected"): _t(S.collected, Role.seller),
    (S.transport_requested, "mark_collected"): _t(S.collected, Role.seller),
    (S.collected, "mark_in_transit"): _t(S.in_transit, Role.seller),
    (S.in_transit, "mark_delivered"): _t(S.delivered, Role.seller),
    (S.delivered, "confirm_receipt"): _t(S.received, Role.buyer),
    (S.received, "complete_with_review"): _t(S.completed, Role.buyer),
    (S.created, "cancel"): _t(S.cancelled, Role.buyer, Role.seller, Role.admin),
    **{(s, "dispute"): _t(S.disputed, Role.buyer, Role.seller) for s in DISPUTABLE},
}

ACTIVE_DELIVERY = tuple(
    s.value for s in DeliveryStatus if s not in (DeliveryStatus.cancelled, DeliveryStatus.confirmed)
)

# Notification type sent to the other party, and the WhatsApp message to the seller for buyer
# actions (SPEC §7).
NOTIFY = {
    "pay_demo": "order_paid",
    "mark_collected": "order_collected",
    "mark_in_transit": "order_in_transit",
    "mark_delivered": "order_delivered",
    "confirm_receipt": "order_received",
    "complete_with_review": "order_completed",
    "cancel": "order_cancelled",
    "dispute": "order_disputed",
}
BUYER_WHATSAPP = {
    "pay_demo": "order_paid",
    "confirm_receipt": "order_received",
    "complete_with_review": "order_completed",
    "cancel": "order_cancelled",
    "dispute": "order_disputed",
}


def role_of(actor: User | None, order: Order) -> Role | None:
    if perm.is_order_buyer(actor, order):
        return Role.buyer
    if perm.is_order_seller(actor, order):
        return Role.seller
    if perm.is_admin(actor):
        return Role.admin
    return None


async def has_active_delivery(db: AsyncSession, order_id: uuid.UUID) -> bool:
    found = await db.scalar(
        select(DeliveryRequest.id).where(
            DeliveryRequest.order_id == order_id, DeliveryRequest.status.in_(ACTIVE_DELIVERY)
        )
    )
    return found is not None


def allowed_actions(
    actor: User | None, order: Order, active_delivery: bool
) -> list[OrderActionName]:
    role = role_of(actor, order)
    return [
        action  # type: ignore[misc]
        for (status, action), t in TRANSITIONS.items()
        if status == order.status
        and role in t.roles
        and not (action in TRANSPORT_STEPS and active_delivery)
    ]


async def act(
    db: AsyncSession,
    actor: User,
    order_id: uuid.UUID,
    action: OrderActionName,
    note: str | None = None,
    review: ReviewIn | None = None,
) -> uuid.UUID:
    order = await db.get(Order, order_id)
    if order is None or not perm.can_read_order(actor, order):
        raise not_found("order_not_found")

    listing = await lock(db, Listing, order.listing_id)  # listing before order (rule 6)
    order = await lock(db, Order, order_id)
    if listing is None or order is None:  # pragma: no cover - FKs
        raise not_found("order_not_found")

    transition = TRANSITIONS.get((OrderStatus(order.status), action))
    if transition is None:
        raise AppError(
            "invalid_transition",
            "This action isn't allowed in the current status",
            409,
            {"status": order.status, "action": action},
        )
    role = role_of(actor, order)
    if role not in transition.roles:
        raise AppError("not_your_action", "You can't do this on this order", 403)
    if action in TRANSPORT_STEPS and await has_active_delivery(db, order.id):
        raise AppError("delivery_active", "The transporter updates this order", 409)
    if review is not None and action != "complete_with_review":
        raise AppError("review_not_allowed", "A review can only be added when completing", 422)

    previous = OrderStatus(order.status)
    if action == "pay_demo":
        # SPEC §5: two events, the second by the system; payment is simulated.
        _event(db, order, actor, previous, S.payment_initiated, note)
        _event(db, order, None, S.payment_initiated, S.payment_confirmed, "Demo payment")
        order.payment_status = PaymentStatus.simulated_paid.value
        order.payment_method = "demo"
        order.payment_provider = "sandbox"
    else:
        _event(db, order, actor, previous, transition.to, note)

    order.status = transition.to.value

    if action == "cancel":
        _return_stock(listing, order)
    if action == "complete_with_review":
        if review is not None:
            db.add(
                Review(
                    order_id=order.id,
                    listing_id=order.listing_id,
                    reviewer_id=actor.id,
                    reviewee_id=order.seller_id,
                    reviewer_role="buyer",
                    **review.model_dump(),
                )
            )
            await db.flush()
            await transport.refresh_transporter_rating(db, order.id)
        await _maybe_mark_sold(db, listing, order.id)

    link = f"/orders?id={order.id}"
    other = order.seller_id if role == Role.buyer else order.buyer_id
    notify(
        db,
        other,
        NOTIFY[action],
        link,
        order_number=order.order_number,
        listing_title=order.listing_title,
    )
    if role == Role.admin:  # admin cancel: tell both parties
        notify(
            db,
            order.seller_id,
            NOTIFY[action],
            link,
            order_number=order.order_number,
            listing_title=order.listing_title,
        )

    effects = AfterCommit()
    if role == Role.buyer and action in BUYER_WHATSAPP:
        phone = await db.scalar(
            select(SellerContact.phone).where(SellerContact.listing_id == order.listing_id)
        )
        effects.whatsapp(phone, BUYER_WHATSAPP[action], order=order.order_number)

    await db.commit()
    await effects.run()
    return order.id


def _event(
    db: AsyncSession,
    order: Order,
    actor: User | None,
    frm: OrderStatus | None,
    to: OrderStatus,
    note: str | None,
) -> None:
    db.add(
        OrderEvent(
            order_id=order.id,
            actor_id=actor.id if actor else None,
            from_status=frm.value if frm else None,
            to_status=to.value,
            note=note,
        )
    )


def _return_stock(listing: Listing, order: Order) -> None:
    """Cancel returns the animals; a reserved listing goes back on sale (SPEC §5, PLAN S6)."""
    listing.quantity_available = min(listing.quantity, listing.quantity_available + order.quantity)
    if listing.status == ListingStatus.reserved and listing.quantity_available > 0:
        listing.status = ListingStatus.published.value


async def _maybe_mark_sold(db: AsyncSession, listing: Listing, completing: uuid.UUID) -> None:
    """PLAN S5: a sold-out listing whose last active order completes becomes `sold`."""
    if listing.status != ListingStatus.reserved or listing.quantity_available > 0:
        return
    active = tuple(s.value for s in OrderStatus if s not in (S.cancelled, S.completed))
    other_active = await db.scalar(
        select(Order.id)
        .where(Order.listing_id == listing.id, Order.id != completing, Order.status.in_(active))
        .limit(1)
    )
    if other_active is None:
        listing.status = ListingStatus.sold.value
