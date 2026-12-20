"""Authorization rules: one function per row of the SPEC §4 matrix (CLAUDE.md rule 2).

Every rule takes the acting `User | None` (None = guest) and answers yes/no from IDs and statuses
only, never from `*_name` snapshot columns (CLAUDE.md rule 3). Services decide what a "no" means
for the response:

- `ensure_visible` → 404 when the actor may not even know the resource exists (SPEC §4);
- `ensure_allowed` → 403 when the actor can see the resource but may not do this.

Offer, order and delivery *actions* are decided by the state machines in Prompts 4 and 5; the rules
here cover who may read those resources and who counts as a party.

Each rule has tests in tests/test_authz_matrix.py.
"""

import uuid
from collections.abc import Iterable

from app.core.errors import forbidden, not_found
from app.models import (
    DeliveryRequest,
    Listing,
    Notification,
    Offer,
    Order,
    Report,
    User,
)
from app.models.enums import DeliveryStatus, ListingStatus, OrderStatus, Role

Actor = User | None

PUBLIC_LISTING_STATUSES = frozenset(
    {ListingStatus.published, ListingStatus.reserved, ListingStatus.sold}
)
# Owner cannot edit (SPEC §4; PLAN S10 adds sold).
OWNER_LOCKED_LISTING_STATUSES = frozenset(
    {ListingStatus.suspended, ListingStatus.rejected, ListingStatus.sold}
)
# PLAN S2: an order in any of these unlocks the seller's contact for its buyer.
CONTACT_UNLOCKING_ORDER_STATUSES = frozenset(
    {
        OrderStatus.payment_confirmed,
        OrderStatus.transport_requested,
        OrderStatus.collected,
        OrderStatus.in_transit,
        OrderStatus.delivered,
        OrderStatus.received,
        OrderStatus.completed,
        OrderStatus.disputed,
    }
)


# PLAN Q3: the assigned transporter sees the pickup contact while the job is under way.
CONTACT_UNLOCKING_DELIVERY_STATUSES = frozenset(
    {
        DeliveryStatus.accepted,
        DeliveryStatus.pickup_scheduled,
        DeliveryStatus.picked_up,
        DeliveryStatus.in_transit,
    }
)


def is_member(actor: Actor) -> bool:
    return actor is not None and actor.is_active and actor.deleted_at is None


def is_admin(actor: Actor) -> bool:
    return is_member(actor) and actor is not None and actor.role == Role.admin


def _is(actor: Actor, user_id: uuid.UUID | None) -> bool:
    return is_member(actor) and actor is not None and user_id is not None and actor.id == user_id


# --- listings --------------------------------------------------------------------------------


def can_read_listing(actor: Actor, listing: Listing) -> bool:
    """Published/reserved/sold: everyone. Anything else (draft, pending_review, expired,
    suspended, rejected): owner and admin only."""
    if listing.status in PUBLIC_LISTING_STATUSES:
        return True
    return _is(actor, listing.seller_id) or is_admin(actor)


def can_create_listing(actor: Actor) -> bool:
    return is_member(actor)


def can_edit_listing(actor: Actor, listing: Listing) -> bool:
    if is_admin(actor):
        return True
    return _is(actor, listing.seller_id) and listing.status not in OWNER_LOCKED_LISTING_STATUSES


def can_moderate_listing(actor: Actor) -> bool:
    """Verification flags, `featured`, suspend, reject, and any status change (admin only)."""
    return is_admin(actor)


def can_read_seller_contact(
    actor: Actor,
    listing: Listing,
    buyer_order_statuses: Iterable[str],
    transporter_delivery_statuses: Iterable[str] = (),
) -> bool:
    """Owner, admin, a buyer holding an order on this listing in a contact-unlocking status (paid
    and not cancelled), or the assigned transporter of a delivery for an order on this listing
    while that delivery is accepted through in transit (PLAN Q3).

    The caller loads the statuses: the actor's own orders on this listing, and the deliveries on
    this listing's orders that are assigned to the actor's transporter profile."""
    if _is(actor, listing.seller_id) or is_admin(actor):
        return True
    if not is_member(actor):
        return False
    return any(s in CONTACT_UNLOCKING_ORDER_STATUSES for s in buyer_order_statuses) or any(
        s in CONTACT_UNLOCKING_DELIVERY_STATUSES for s in transporter_delivery_statuses
    )


# --- offers and orders -----------------------------------------------------------------------


def can_create_offer(actor: Actor, listing: Listing) -> bool:
    """Any member except the listing's owner (admins included, on others' listings)."""
    return is_member(actor) and not _is(actor, listing.seller_id)


def can_read_offer(actor: Actor, offer: Offer) -> bool:
    return _is(actor, offer.buyer_id) or _is(actor, offer.seller_id) or is_admin(actor)


def can_read_order(actor: Actor, order: Order) -> bool:
    return _is(actor, order.buyer_id) or _is(actor, order.seller_id) or is_admin(actor)


def is_order_buyer(actor: Actor, order: Order) -> bool:
    return _is(actor, order.buyer_id)


def is_order_seller(actor: Actor, order: Order) -> bool:
    return _is(actor, order.seller_id)


# --- delivery --------------------------------------------------------------------------------


def can_read_delivery_request(
    actor: Actor,
    request: DeliveryRequest,
    order: Order,
    assigned_transporter_user_id: uuid.UUID | None,
) -> bool:
    """Order buyer, order seller, the assigned transporter, or an admin. Unassigned open requests
    are listed to eligible transporters separately, with limited fields (Prompt 5)."""
    if request.order_id != order.id:
        return False
    return (
        _is(actor, order.buyer_id)
        or _is(actor, order.seller_id)
        or _is(actor, assigned_transporter_user_id)
        or is_admin(actor)
    )


# --- reviews, notifications, reports ---------------------------------------------------------


def can_create_review(actor: Actor, order: Order) -> bool:
    """Only the order's buyer, and only through complete_with_review. Admins can't review."""
    return _is(actor, order.buyer_id)


def can_access_notification(actor: Actor, notification: Notification) -> bool:
    """Own notifications only, admins included."""
    return _is(actor, notification.user_id)


def can_create_report(actor: Actor) -> bool:
    return is_member(actor)


def can_read_report(actor: Actor, report: Report) -> bool:
    return _is(actor, report.reporter_id) or is_admin(actor)


def can_resolve_report(actor: Actor) -> bool:
    return is_admin(actor)


def can_use_admin_endpoints(actor: Actor) -> bool:
    return is_admin(actor)


# --- turning a rule into a response ----------------------------------------------------------


def ensure_visible(allowed: bool) -> None:
    """404 for outsiders asking about a private resource, so IDs aren't confirmed (SPEC §4)."""
    if not allowed:
        raise not_found()


def ensure_allowed(allowed: bool, code: str = "forbidden") -> None:
    """403 when the actor can see the resource but may not perform the action."""
    if not allowed:
        raise forbidden(code)
