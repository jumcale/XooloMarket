"""Transporter profiles and the delivery-request state machine (SPEC §5, PLAN C2/S7/S8/S9/Q3).

The delivery machine is the only writer of an order's transport statuses while a delivery is
active: picking up, moving and delivering a delivery request moves its order in the same
transaction. Lock order: order, then delivery request (after listing and offer, rule 6).

Decision order for an action:
    1. can't see the request                           -> 404
    2. no transition for (status, action)              -> 409 invalid_transition
    3. order disputed or cancelled                     -> 409 order_disputed / order_not_active
    4. actor's role can't perform it                   -> 403 not_your_action
"""

import uuid
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, forbidden, not_found
from app.lib.ids import business_today
from app.models import (
    DeliveryEvent,
    DeliveryRequest,
    Listing,
    Order,
    OrderEvent,
    Review,
    SellerContact,
    TransporterProfile,
    User,
)
from app.models.enums import DeliveryStatus, OrderStatus
from app.schemas.transport import (
    DeliveryActionName,
    DeliveryCreate,
    DeliveryEventOut,
    DeliveryOut,
    OpenDeliveryOut,
    PickupContact,
    TransporterOut,
    TransporterProfileIn,
)
from app.services import permissions as perm
from app.services.db_helpers import lock
from app.services.notifications import notify

D = DeliveryStatus
O = OrderStatus  # noqa: E741


class DRole(StrEnum):
    buyer = "buyer"
    seller = "seller"
    transporter = "transporter"  # the assigned one
    candidate = "candidate"  # an active, verified transporter who may quote an open request
    admin = "admin"


@dataclass(frozen=True)
class Transition:
    roles: frozenset[DRole]
    to: DeliveryStatus
    order_from: tuple[OrderStatus, ...] = ()  # the order must be in one of these...
    order_to: OrderStatus | None = None  # ...and moves here


def _t(
    to: DeliveryStatus,
    *roles: DRole,
    order: tuple[tuple[OrderStatus, ...], OrderStatus] | None = None,
) -> Transition:
    return Transition(frozenset(roles), to, *(order or ((), None)))


T = DRole
TRANSITIONS: dict[tuple[DeliveryStatus, str], Transition] = {
    (D.requested, "quote"): _t(D.quoted, T.transporter, T.candidate),
    (D.quoted, "accept_quote"): _t(D.accepted, T.buyer),
    (D.accepted, "schedule_pickup"): _t(D.pickup_scheduled, T.transporter),
    (D.pickup_scheduled, "mark_picked_up"): _t(
        D.picked_up, T.transporter, order=((O.transport_requested,), O.collected)
    ),
    (D.picked_up, "mark_in_transit"): _t(
        D.in_transit, T.transporter, order=((O.collected,), O.in_transit)
    ),
    (D.in_transit, "mark_delivered"): _t(
        D.delivered, T.transporter, order=((O.in_transit,), O.delivered)
    ),
    # PLAN S8: the buyer's confirmation also confirms receipt of the order.
    (D.delivered, "confirm"): _t(D.confirmed, T.buyer, order=((O.delivered,), O.received)),
    **{
        (s, "cancel"): _t(
            D.cancelled, T.buyer, order=((O.transport_requested,), O.payment_confirmed)
        )
        for s in (D.requested, D.quoted, D.accepted)
    },
}

ACTIVE = tuple(s.value for s in D if s not in (D.cancelled, D.confirmed))
NOTIFY_TYPE = {
    "quote": "delivery_quoted",
    "accept_quote": "delivery_quote_accepted",
    "schedule_pickup": "delivery_pickup_scheduled",
    "mark_picked_up": "delivery_picked_up",
    "mark_in_transit": "delivery_in_transit",
    "mark_delivered": "delivery_delivered",
    "confirm": "delivery_confirmed",
    "cancel": "delivery_cancelled",
}


# --- profiles ---------------------------------------------------------------------------------


def profile_out(p: TransporterProfile) -> TransporterOut:
    return TransporterOut(
        id=p.id,
        user_id=p.user_id,
        business_name=p.business_name,
        owner_name=p.owner_name,
        phone=p.phone,
        vehicle_info=p.vehicle_info,
        vehicle_capacity=p.vehicle_capacity,
        service_areas=p.service_areas,
        base_rate=p.base_rate,
        rate_per_km=p.rate_per_km,
        currency=p.currency,
        verified=p.verified,
        rating=p.rating,
        completed_jobs=p.completed_jobs,
        active=p.active,
    )


async def my_profile(db: AsyncSession, actor: User) -> TransporterProfile | None:
    return await db.scalar(select(TransporterProfile).where(TransporterProfile.user_id == actor.id))


async def upsert_profile(
    db: AsyncSession, actor: User, data: TransporterProfileIn
) -> TransporterOut:
    if not perm.is_member(actor):
        raise forbidden()
    profile = await my_profile(db, actor)
    fields = data.model_dump(mode="json") | {
        "base_rate": data.base_rate,
        "rate_per_km": data.rate_per_km,
        "service_areas": sorted({r.value for r in data.service_areas}),
    }
    if profile is None:
        profile = TransporterProfile(user_id=actor.id, **fields)
        db.add(profile)
    else:
        for key, value in fields.items():
            setattr(profile, key, value)
    await db.commit()
    await db.refresh(profile)
    return profile_out(profile)


async def list_transporters(db: AsyncSession, region: str | None) -> list[TransporterOut]:
    stmt = select(TransporterProfile).where(TransporterProfile.active)
    if region:
        stmt = stmt.where(TransporterProfile.service_areas.contains([region]))
    stmt = stmt.order_by(
        TransporterProfile.verified.desc(),
        TransporterProfile.rating.desc().nulls_last(),
        TransporterProfile.completed_jobs.desc(),
        TransporterProfile.business_name,
    )
    return [profile_out(p) for p in await db.scalars(stmt.limit(100))]


def _can_quote_open(profile: TransporterProfile | None) -> bool:
    return profile is not None and profile.active and profile.verified


# --- reading ----------------------------------------------------------------------------------


async def _role(
    db: AsyncSession, actor: User, request: DeliveryRequest, order: Order
) -> DRole | None:
    if perm.is_order_buyer(actor, order):
        return DRole.buyer
    if perm.is_order_seller(actor, order):
        return DRole.seller
    profile = await my_profile(db, actor)
    if profile is not None and perm.is_member(actor):
        if request.transporter_profile_id == profile.id:
            return DRole.transporter
        if (
            request.transporter_profile_id is None
            and request.status == D.requested
            and _can_quote_open(profile)
            and request.pickup_region in profile.service_areas
        ):
            return DRole.candidate
    if perm.is_admin(actor):
        return DRole.admin
    return None


def _allowed(
    role: DRole | None, request: DeliveryRequest, order: Order
) -> list[DeliveryActionName]:
    if order.status in (O.disputed, O.cancelled):
        return []  # frozen (PLAN S7)
    return [
        action  # type: ignore[misc]
        for (status, action), t in TRANSITIONS.items()
        if status == request.status and role in t.roles
    ]


async def detail(db: AsyncSession, actor: User, request_id: uuid.UUID) -> DeliveryOut:
    request = await db.get(DeliveryRequest, request_id, populate_existing=True)
    order = await db.get(Order, request.order_id, populate_existing=True) if request else None
    if request is None or order is None:
        raise not_found("delivery_not_found")
    role = await _role(db, actor, request, order)
    if role is None:
        raise not_found("delivery_not_found")
    return (await _out(db, [(request, order)], {request.id: role}))[0]


async def _out(
    db: AsyncSession,
    rows: list[tuple[DeliveryRequest, Order]],
    roles: dict[uuid.UUID, DRole],
) -> list[DeliveryOut]:
    if not rows:
        return []
    profile_ids = {r.transporter_profile_id for r, _ in rows if r.transporter_profile_id}
    profiles = {
        p.id: p
        for p in await db.scalars(
            select(TransporterProfile).where(TransporterProfile.id.in_(profile_ids))
        )
    }
    events: dict[uuid.UUID, list[DeliveryEventOut]] = {r.id: [] for r, _ in rows}
    for e in await db.scalars(
        select(DeliveryEvent)
        .where(DeliveryEvent.delivery_request_id.in_(events))
        .order_by(DeliveryEvent.seq)
    ):
        events[e.delivery_request_id].append(
            DeliveryEventOut(
                from_status=e.from_status,
                to_status=e.to_status,
                actor_id=e.actor_id,
                note=e.note,
                created_at=e.created_at,
            )
        )
    out = []
    for request, order in rows:
        role = roles[request.id]
        contact = None
        if role == DRole.transporter and request.status in perm.CONTACT_UNLOCKING_DELIVERY_STATUSES:
            contact = await _pickup_contact(db, order)
        profile = (
            profiles.get(request.transporter_profile_id) if request.transporter_profile_id else None
        )
        out.append(
            DeliveryOut(
                id=request.id,
                order_id=order.id,
                order_number=order.order_number,
                order_status=order.status,
                listing_title=order.listing_title,
                species=order.species,
                quantity=order.quantity,
                pickup_area=request.pickup_area,
                pickup_region=request.pickup_region,
                destination=request.destination,
                preferred_date=request.preferred_date,
                special_requirements=request.special_requirements,
                quote_price=request.quote_price,
                currency=request.currency,
                status=request.status,
                transporter=profile_out(profile) if profile else None,
                my_role=role.value,
                pickup_contact=contact,
                created_at=request.created_at,
                updated_at=request.updated_at,
                events=events[request.id],
                allowed_actions=_allowed(role, request, order),
            )
        )
    return out


async def _pickup_contact(db: AsyncSession, order: Order) -> PickupContact | None:
    contact = await db.scalar(
        select(SellerContact).where(SellerContact.listing_id == order.listing_id)
    )
    if contact is None:
        return None
    buyer_phone = await db.scalar(select(User.phone).where(User.id == order.buyer_id))
    return PickupContact(
        seller_phone=contact.phone, exact_location=contact.exact_location, buyer_phone=buyer_phone
    )


async def my_requests(db: AsyncSession, actor: User, as_: str | None) -> list[DeliveryOut]:
    profile = await my_profile(db, actor)
    stmt = select(DeliveryRequest, Order).join(Order, Order.id == DeliveryRequest.order_id)
    conditions = []
    if as_ in (None, "buyer"):
        conditions.append(Order.buyer_id == actor.id)
    if as_ in (None, "seller"):
        conditions.append(Order.seller_id == actor.id)
    if as_ in (None, "transporter") and profile is not None:
        conditions.append(DeliveryRequest.transporter_profile_id == profile.id)
    if not conditions:
        return []
    result = await db.execute(
        stmt.where(or_(*conditions)).order_by(DeliveryRequest.created_at.desc()).limit(100)
    )
    rows: list[tuple[DeliveryRequest, Order]] = [(r, o) for r, o in result]
    roles = {}
    for request, order in rows:
        role = await _role(db, actor, request, order)
        assert role is not None  # noqa: S101 - every row matched one of the conditions above
        roles[request.id] = role
    return await _out(db, rows, roles)


async def open_requests(db: AsyncSession, actor: User) -> list[OpenDeliveryOut]:
    """Requested, unassigned jobs in the caller's service areas (SPEC §6), excluding orders the
    caller is a party to (PLAN S9). Only active, verified transporters may look."""
    profile = await my_profile(db, actor)
    if not _can_quote_open(profile) or profile is None:
        raise forbidden("not_verified_transporter")
    stmt = (
        select(DeliveryRequest, Order)
        .join(Order, Order.id == DeliveryRequest.order_id)
        .where(
            DeliveryRequest.status == D.requested,
            DeliveryRequest.transporter_profile_id.is_(None),
            DeliveryRequest.pickup_region.in_(profile.service_areas),
            Order.buyer_id != actor.id,
            Order.seller_id != actor.id,
            Order.status == O.transport_requested,
        )
        .order_by(DeliveryRequest.created_at.desc())
        .limit(100)
    )
    return [
        OpenDeliveryOut(
            id=r.id,
            species=o.species,
            quantity=o.quantity,
            pickup_area=r.pickup_area,
            pickup_region=r.pickup_region,
            destination=r.destination,
            preferred_date=r.preferred_date,
            special_requirements=r.special_requirements,
            currency=r.currency,
            created_at=r.created_at,
        )
        for r, o in await db.execute(stmt)
    ]


# --- create -----------------------------------------------------------------------------------


async def create(
    db: AsyncSession, actor: User, order_id: uuid.UUID, data: DeliveryCreate
) -> uuid.UUID:
    order = await db.get(Order, order_id)
    if order is None or not perm.can_read_order(actor, order):
        raise not_found("order_not_found")
    perm.ensure_allowed(perm.is_order_buyer(actor, order), "not_order_buyer")

    order = await lock(db, Order, order_id) or order
    if order.status != O.payment_confirmed:
        raise AppError(
            "order_not_ready",
            "Transport can be requested once the order is paid",
            409,
            {"status": order.status},
        )
    if data.preferred_date is not None and data.preferred_date < business_today().date():
        raise AppError("invalid_date", "The preferred date can't be in the past", 422)

    if data.transporter_profile_id is not None:
        chosen = await db.get(TransporterProfile, data.transporter_profile_id)
        if chosen is None or not chosen.active:
            raise AppError("transporter_unavailable", "That transporter is not available", 422)
        if chosen.user_id in (order.buyer_id, order.seller_id):  # PLAN S9
            raise AppError("own_order", "A party to the order can't transport it", 422)

    listing = await db.get(Listing, order.listing_id)
    assert listing is not None  # noqa: S101 - FK
    request = DeliveryRequest(
        order_id=order.id,
        transporter_profile_id=data.transporter_profile_id,
        pickup_area=data.pickup_area or listing.public_location or listing.district,
        pickup_region=(data.pickup_region.value if data.pickup_region else listing.region),
        destination=data.destination,
        preferred_date=data.preferred_date,
        special_requirements=data.special_requirements,
        currency=order.currency,
        status=D.requested.value,
    )
    db.add(request)
    try:
        await db.flush()
    except IntegrityError as exc:  # pragma: no cover - the status check above prevents it
        await db.rollback()
        raise AppError("delivery_exists", "This order already has a delivery request", 409) from exc

    db.add(
        DeliveryEvent(
            delivery_request_id=request.id,
            actor_id=actor.id,
            from_status=None,
            to_status=D.requested.value,
        )
    )
    db.add(
        OrderEvent(
            order_id=order.id,
            actor_id=None,
            from_status=order.status,
            to_status=O.transport_requested.value,
            note="Transport requested",
        )
    )
    order.status = O.transport_requested.value  # set by the system (SPEC §5)

    notify(
        db,
        order.seller_id,
        "delivery_requested",
        f"/transport?request={request.id}",
        order_number=order.order_number,
    )
    if data.transporter_profile_id is not None:
        chosen_user = await db.scalar(
            select(TransporterProfile.user_id).where(
                TransporterProfile.id == data.transporter_profile_id
            )
        )
        if chosen_user:
            notify(
                db,
                chosen_user,
                "delivery_assigned",
                f"/transport?request={request.id}",
                order_number=order.order_number,
            )
    await db.commit()
    return request.id


# --- actions ----------------------------------------------------------------------------------


async def act(
    db: AsyncSession,
    actor: User,
    request_id: uuid.UUID,
    action: DeliveryActionName,
    quote_price: Decimal | None = None,
    note: str | None = None,
) -> uuid.UUID:
    request = await db.get(DeliveryRequest, request_id)
    order = await db.get(Order, request.order_id) if request else None
    if request is None or order is None or await _role(db, actor, request, order) is None:
        raise not_found("delivery_not_found")

    order = await lock(db, Order, order.id)
    request = await lock(db, DeliveryRequest, request_id)
    if order is None or request is None:  # pragma: no cover - FKs
        raise not_found("delivery_not_found")
    role = await _role(db, actor, request, order)
    if role is None:  # e.g. another transporter claimed it while we waited for the lock
        raise not_found("delivery_not_found")

    transition = TRANSITIONS.get((DeliveryStatus(request.status), action))
    if transition is None:
        raise AppError(
            "invalid_transition",
            "This action isn't allowed in the current status",
            409,
            {"status": request.status, "action": action},
        )
    if order.status == O.disputed:
        raise AppError("order_disputed", "The order is disputed; an admin will resolve it", 409)
    if order.status == O.cancelled:
        raise AppError("order_not_active", "The order was cancelled", 409)
    if role not in transition.roles:
        raise AppError("not_your_action", "You can't do this on this delivery", 403)
    if transition.order_to is not None and order.status not in transition.order_from:
        raise AppError(
            "order_state_mismatch",
            "The order is not in the expected state",
            409,
            {"order_status": order.status},
        )

    if action == "quote":
        if quote_price is None:
            raise AppError("quote_price_required", "Enter a price for the job", 422)
        if role == DRole.candidate:
            profile = await my_profile(db, actor)
            assert profile is not None  # noqa: S101 - candidates have a profile
            if actor.id in (order.buyer_id, order.seller_id):  # PLAN S9
                raise AppError("own_order", "A party to the order can't transport it", 403)
            request.transporter_profile_id = profile.id  # the quoting transporter is assigned
        request.quote_price = quote_price
    elif quote_price is not None:
        raise AppError("quote_price_not_allowed", "A price can only be sent with a quote", 422)

    db.add(
        DeliveryEvent(
            delivery_request_id=request.id,
            actor_id=actor.id,
            from_status=request.status,
            to_status=transition.to.value,
            note=note,
        )
    )
    request.status = transition.to.value

    if transition.order_to is not None:
        db.add(
            OrderEvent(
                order_id=order.id,
                actor_id=actor.id,
                from_status=order.status,
                to_status=transition.order_to.value,
                note=note,
            )
        )
        order.status = transition.order_to.value

    if action == "confirm":
        profile = await db.get(TransporterProfile, request.transporter_profile_id)
        if profile is not None:
            profile.completed_jobs += 1

    await _notify(db, action, request, order, role)
    await db.commit()
    return request.id


async def _notify(
    db: AsyncSession, action: str, request: DeliveryRequest, order: Order, role: DRole
) -> None:
    link = f"/transport?request={request.id}"
    recipients = {order.buyer_id, order.seller_id}
    if request.transporter_profile_id:
        transporter_user = await db.scalar(
            select(TransporterProfile.user_id).where(
                TransporterProfile.id == request.transporter_profile_id
            )
        )
        if transporter_user:
            recipients.add(transporter_user)
    actor_ids = {order.buyer_id} if role == DRole.buyer else set()
    for user_id in recipients - actor_ids:
        notify(
            db,
            user_id,
            NOTIFY_TYPE[action],
            link,
            order_number=order.order_number,
            quote_price=request.quote_price,
            currency=request.currency,
        )


async def cancel_active_for_order(db: AsyncSession, order: Order, actor: User | None) -> None:
    """Used by admin dispute resolution (cancelled) and account deletion. Caller commits."""
    for request in await db.scalars(
        select(DeliveryRequest)
        .where(DeliveryRequest.order_id == order.id, DeliveryRequest.status.in_(ACTIVE))
        .with_for_update()
    ):
        db.add(
            DeliveryEvent(
                delivery_request_id=request.id,
                actor_id=actor.id if actor else None,
                from_status=request.status,
                to_status=D.cancelled.value,
                note="Order cancelled",
            )
        )
        request.status = D.cancelled.value


async def refresh_transporter_rating(db: AsyncSession, order_id: uuid.UUID) -> None:
    """PLAN A9: a transporter's rating is the average `delivery` sub-rating on orders whose
    delivery they confirmed. Called after a review is saved; caller commits."""
    profile_id = await db.scalar(
        select(DeliveryRequest.transporter_profile_id).where(
            DeliveryRequest.order_id == order_id, DeliveryRequest.status == D.confirmed
        )
    )
    if profile_id is None:
        return
    avg = await db.scalar(
        select(func.round(func.avg(Review.delivery), 2))
        .join(DeliveryRequest, DeliveryRequest.order_id == Review.order_id)
        .where(
            DeliveryRequest.transporter_profile_id == profile_id,
            DeliveryRequest.status == D.confirmed,
            Review.delivery.is_not(None),
        )
    )
    profile = await db.get(TransporterProfile, profile_id)
    if profile is not None:
        profile.rating = Decimal(avg) if avg is not None else None
