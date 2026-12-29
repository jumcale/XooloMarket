"""Listings: browse, detail, create, edit, owner status actions, contact, views, favorites."""

import hashlib
import hmac
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, not_authenticated, not_found
from app.integrations.storage import image_urls
from app.lib.ids import marketplace_id
from app.lib.regions import is_valid_district
from app.models import (
    DeliveryRequest,
    Favorite,
    Listing,
    ListingPhoto,
    ListingPriceHistory,
    ListingViewDedup,
    Offer,
    Order,
    Review,
    SellerContact,
    TransporterProfile,
    User,
    listing_marketplace_seq,
)
from app.models.enums import OPEN_OFFER_STATUSES, ListingStatus, OfferStatus, OrderStatus
from app.schemas.listing import (
    ContactOut,
    ListingAction,
    ListingCard,
    ListingCreate,
    ListingDetail,
    ListingSort,
    ListingUpdate,
    MyListing,
    PhotoOut,
    PricePoint,
    SellerSummary,
)
from app.services import permissions as perm
from app.services.db_helpers import lock
from app.services.notifications import notify
from app.services.uploads import MAX_PHOTOS_PER_LISTING, image_size, owns_upload

BROWSE_STATUSES = (ListingStatus.published.value, ListingStatus.reserved.value)  # PLAN A2
VIEW_DEDUP_WINDOW = timedelta(hours=6)
ACTIVE_ORDER_STATUSES = tuple(
    s.value for s in OrderStatus if s not in (OrderStatus.cancelled, OrderStatus.completed)
)

# Owner status actions (SPEC §5 "Listing status"): action -> (from statuses, to status).
OWNER_TRANSITIONS: dict[str, tuple[tuple[ListingStatus, ...], ListingStatus]] = {
    "publish": ((ListingStatus.draft,), ListingStatus.published),
    "unpublish": ((ListingStatus.published,), ListingStatus.draft),
    "mark_sold": ((ListingStatus.published,), ListingStatus.sold),
    "expire": ((ListingStatus.published,), ListingStatus.expired),
    "relist": ((ListingStatus.reserved,), ListingStatus.published),  # only with no active order
}


@dataclass(frozen=True)
class BrowseFilters:
    q: str | None = None
    species: str | None = None
    region: str | None = None
    district: str | None = None
    max_price: Decimal | None = None
    currency: str | None = None
    verified_only: bool = False
    delivery: bool | None = None
    sort: ListingSort = "newest"
    page: int = 1
    limit: int = 20


# --- reading ----------------------------------------------------------------------------------


def _first_photo_key() -> Any:
    return (
        select(ListingPhoto.storage_key)
        .where(ListingPhoto.listing_id == Listing.id)
        .order_by(ListingPhoto.position)
        .limit(1)
        .correlate(Listing)
        .scalar_subquery()
    )


def _card_query() -> Select[Listing, User, str | None]:
    return select(Listing, User, _first_photo_key().label("photo")).join(
        User, User.id == Listing.seller_id
    )


def _seller(user: User, rating: tuple[Decimal | None, int] = (None, 0)) -> SellerSummary:
    return SellerSummary(
        id=user.id,
        full_name=user.full_name,
        phone_verified=user.phone_verified,
        identity_verified=user.identity_verified,
        business_verified=user.business_verified,
        rating_avg=rating[0],
        rating_count=rating[1],
    )


def _card_fields(listing: Listing, seller: User, photo_key: str | None) -> dict[str, Any]:
    return {
        **{f: getattr(listing, f) for f in ListingCard.model_fields if hasattr(listing, f)},
        "thumb_url": image_urls(photo_key)[1] if photo_key else None,
        "seller": _seller(seller),
    }


def to_card(listing: Listing, seller: User, photo_key: str | None) -> ListingCard:
    return ListingCard(**_card_fields(listing, seller, photo_key))


async def browse(db: AsyncSession, f: BrowseFilters) -> tuple[list[ListingCard], int]:
    stmt = _card_query().where(Listing.status.in_(BROWSE_STATUSES))
    if f.q:
        query = func.websearch_to_tsquery("simple", f.q)
        stmt = stmt.where(Listing.search_vector.op("@@")(query))
    if f.species:
        stmt = stmt.where(Listing.species == f.species)
    if f.region:
        stmt = stmt.where(Listing.region == f.region)
    if f.district:
        stmt = stmt.where(Listing.district == f.district)
    if f.currency:
        stmt = stmt.where(Listing.currency == f.currency)
    if f.max_price is not None:
        stmt = stmt.where(Listing.price <= f.max_price)
    if f.verified_only:  # checked by admins on the listing itself (PLAN A17)
        stmt = stmt.where(or_(Listing.veterinarian_verified, Listing.inspection_completed))
    if f.delivery is not None:
        stmt = stmt.where(Listing.delivery_available.is_(f.delivery))

    total = int(await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)

    order: list[Any]
    if f.sort == "price_asc":
        order = [Listing.price.asc()]
    elif f.sort == "price_desc":
        order = [Listing.price.desc()]
    elif f.sort == "relevance" and f.q:
        order = [
            func.ts_rank(Listing.search_vector, func.websearch_to_tsquery("simple", f.q)).desc()
        ]
    else:
        order = []
    stmt = stmt.order_by(*order, Listing.featured.desc(), Listing.created_at.desc(), Listing.id)
    rows = await db.execute(stmt.offset((f.page - 1) * f.limit).limit(f.limit))
    return [to_card(listing, seller, photo) for listing, seller, photo in rows], total


async def featured(db: AsyncSession, limit: int = 8) -> list[ListingCard]:
    stmt = (
        _card_query()
        .where(Listing.status == ListingStatus.published, Listing.featured)
        .order_by(Listing.created_at.desc())
        .limit(limit)
    )
    return [to_card(listing, seller, photo) for listing, seller, photo in await db.execute(stmt)]


async def mine(db: AsyncSession, actor: User) -> list[MyListing]:
    """The caller's own listings in every status, drafts included."""
    stmt = _card_query().where(Listing.seller_id == actor.id)
    rows = (await db.execute(stmt.order_by(Listing.created_at.desc()).limit(200))).all()
    return [
        MyListing(
            **_card_fields(listing, seller, photo),
            quantity=listing.quantity,
            allowed_status_actions=await owner_status_actions(db, listing),
        )
        for listing, seller, photo in rows
    ]


async def seller_rating(db: AsyncSession, seller_id: uuid.UUID) -> tuple[Decimal | None, int]:
    avg, count = (
        await db.execute(
            select(func.round(func.avg(Review.rating), 2), func.count(Review.id)).where(
                Review.reviewee_id == seller_id
            )
        )
    ).one()
    return (Decimal(avg) if avg is not None else None), int(count)


async def _visible_listing(db: AsyncSession, actor: User | None, listing_id: uuid.UUID) -> Listing:
    listing = await db.get(Listing, listing_id)
    if listing is None or not perm.can_read_listing(actor, listing):
        raise not_found("listing_not_found")
    return listing


async def detail(db: AsyncSession, actor: User | None, listing_id: uuid.UUID) -> ListingDetail:
    listing = await _visible_listing(db, actor, listing_id)
    seller = await db.get(User, listing.seller_id)
    if seller is None:  # pragma: no cover - FK guarantees it
        raise not_found("listing_not_found")
    photos = list(
        await db.scalars(
            select(ListingPhoto)
            .where(ListingPhoto.listing_id == listing.id)
            .order_by(ListingPhoto.position)
        )
    )
    history = list(
        await db.scalars(
            select(ListingPriceHistory)
            .where(ListingPriceHistory.listing_id == listing.id)
            .order_by(ListingPriceHistory.created_at, ListingPriceHistory.id)
        )
    )
    is_owner = actor is not None and actor.id == listing.seller_id
    fields = _card_fields(listing, seller, photos[0].storage_key if photos else None)
    fields["seller"] = _seller(seller, await seller_rating(db, seller.id))
    return ListingDetail(
        **fields,
        quantity=listing.quantity,
        color=listing.color,
        purpose=listing.purpose,
        description=listing.description,
        video_url=listing.video_url,
        photos=[_photo_out(p) for p in photos],
        price_history=[
            PricePoint(price=h.price, note=h.note, created_at=h.created_at) for h in history
        ],
        is_owner=is_owner,
        allowed_status_actions=(
            await owner_status_actions(db, listing) if is_owner and is_usable(actor) else []
        ),
    )


def is_usable(actor: User | None) -> bool:
    return perm.is_member(actor)


def _photo_out(photo: ListingPhoto) -> PhotoOut:
    url, thumb = image_urls(photo.storage_key)
    return PhotoOut(
        storage_key=photo.storage_key,
        url=url,
        thumb_url=thumb,
        position=photo.position,
        width=photo.width,
        height=photo.height,
    )


# --- writing ----------------------------------------------------------------------------------


def _check_location(region: str, district: str) -> None:
    if not is_valid_district(region, district):
        raise AppError(
            "invalid_district",
            "District does not belong to the region",
            422,
            {"region": region, "district": district},
        )


async def _resolve_photos(actor: User, keys: list[str]) -> list[tuple[str, int, int]]:
    if len(keys) > MAX_PHOTOS_PER_LISTING:
        raise AppError("too_many_photos", "A listing can have at most 8 photos", 422)
    if len(set(keys)) != len(keys):
        raise AppError("duplicate_photo", "The same photo was added twice", 422)
    resolved = []
    for key in keys:
        if not owns_upload(actor, key):
            raise AppError("photo_not_owned", "Photos must be your own uploads", 422)
        size = await image_size(key)
        if size is None:
            raise AppError("photo_not_found", "Uploaded photo not found", 422)
        resolved.append((key, *size))
    return resolved


async def _replace_photos(
    db: AsyncSession, listing: Listing, photos: list[tuple[str, int, int]]
) -> None:
    await db.execute(delete(ListingPhoto).where(ListingPhoto.listing_id == listing.id))
    for position, (key, width, height) in enumerate(photos):
        db.add(
            ListingPhoto(
                listing_id=listing.id,
                storage_key=key,
                position=position,
                width=width,
                height=height,
            )
        )


async def create(db: AsyncSession, actor: User, data: ListingCreate) -> uuid.UUID:
    """Listing, private contact, photos and initial price history in one transaction (SPEC §6)."""
    if not perm.can_create_listing(actor):
        raise not_authenticated()
    _check_location(data.region, data.district)
    photos = await _resolve_photos(actor, data.photo_keys)
    seq = int(await db.scalar(select(listing_marketplace_seq.next_value())) or 0)

    listing = Listing(
        marketplace_id=marketplace_id(data.species, seq),
        seller_id=actor.id,
        seller_name_snapshot=actor.full_name,
        quantity_available=data.quantity,
        status=(ListingStatus.published if data.publish else ListingStatus.draft).value,
        **data.model_dump(
            exclude={"contact_phone", "exact_location", "photo_keys", "publish"}, mode="json"
        )
        | {"price": data.price, "age_years": data.age_years, "weight_kg": data.weight_kg},
    )
    db.add(listing)
    await db.flush()
    db.add(
        SellerContact(
            listing_id=listing.id, phone=data.contact_phone, exact_location=data.exact_location
        )
    )
    db.add(ListingPriceHistory(listing_id=listing.id, price=listing.price, note="initial"))
    await _replace_photos(db, listing, photos)
    await db.commit()
    return listing.id


_EDITABLE = {
    "seller_type",
    "title",
    "breed",
    "sex",
    "age_years",
    "weight_kg",
    "color",
    "health_status",
    "purpose",
    "description",
    "price_type",
    "public_location",
    "video_url",
    "delivery_available",
}


async def update_listing(
    db: AsyncSession, actor: User, listing_id: uuid.UUID, data: ListingUpdate
) -> uuid.UUID:
    listing = await _visible_listing(db, actor, listing_id)
    perm.ensure_allowed(perm.can_edit_listing(actor, listing), "listing_not_editable")
    listing = await lock(db, Listing, listing_id) or listing
    perm.ensure_allowed(perm.can_edit_listing(actor, listing), "listing_not_editable")

    changes = data.model_dump(exclude_unset=True)
    for field in _EDITABLE & changes.keys():
        value = getattr(data, field)
        setattr(listing, field, value.value if hasattr(value, "value") else value)

    if "region" in changes or "district" in changes:
        region = data.region.value if data.region else listing.region
        district = data.district or listing.district
        _check_location(region, district)
        listing.region, listing.district = region, district

    if data.price is not None and data.price != listing.price:
        listing.price = data.price
        db.add(ListingPriceHistory(listing_id=listing.id, price=data.price, note="price_update"))

    if data.quantity is not None and data.quantity != listing.quantity:
        committed = listing.quantity - listing.quantity_available
        if data.quantity < committed:  # PLAN S10: can't drop below animals already ordered
            raise AppError(
                "quantity_below_committed",
                "Quantity can't be lower than animals already in orders",
                409,
                {"committed": committed},
            )
        listing.quantity = data.quantity
        listing.quantity_available = data.quantity - committed
        if listing.status == ListingStatus.reserved and listing.quantity_available > 0:
            listing.status = ListingStatus.published.value

    if data.contact_phone is not None or "exact_location" in changes:
        contact = await db.scalar(
            select(SellerContact).where(SellerContact.listing_id == listing.id)
        )
        if contact is None:  # pragma: no cover - created with the listing
            raise not_found()
        if data.contact_phone is not None:
            contact.phone = data.contact_phone
        if "exact_location" in changes:
            contact.exact_location = data.exact_location

    if data.photo_keys is not None:
        current = set(
            await db.scalars(
                select(ListingPhoto.storage_key).where(ListingPhoto.listing_id == listing.id)
            )
        )
        # Keys already on the listing stay valid even if an admin or seed attached them.
        new_keys = [k for k in data.photo_keys if k not in current]
        new = {k: (k, w, h) for k, w, h in await _resolve_photos(actor, new_keys)}
        kept = {
            p.storage_key: (p.storage_key, p.width, p.height)
            for p in await db.scalars(
                select(ListingPhoto).where(ListingPhoto.listing_id == listing.id)
            )
        }
        await _replace_photos(db, listing, [new.get(k) or kept[k] for k in data.photo_keys])

    await db.commit()
    return listing.id


# --- owner status actions ---------------------------------------------------------------------


async def _has_active_orders(db: AsyncSession, listing_id: uuid.UUID) -> bool:
    found = await db.scalar(
        select(Order.id)
        .where(Order.listing_id == listing_id, Order.status.in_(ACTIVE_ORDER_STATUSES))
        .limit(1)
    )
    return found is not None


async def owner_status_actions(db: AsyncSession, listing: Listing) -> list[ListingAction]:
    actions: list[ListingAction] = []
    for action, (sources, _) in OWNER_TRANSITIONS.items():
        if listing.status in sources:
            if action == "relist" and await _has_active_orders(db, listing.id):
                continue
            actions.append(action)  # type: ignore[arg-type]
    return actions


async def change_status(
    db: AsyncSession, actor: User, listing_id: uuid.UUID, action: ListingAction
) -> uuid.UUID:
    listing = await _visible_listing(db, actor, listing_id)
    perm.ensure_allowed(actor.id == listing.seller_id, "not_listing_owner")
    listing = await lock(db, Listing, listing_id) or listing
    if listing.status in (ListingStatus.suspended, ListingStatus.rejected):
        raise AppError("listing_locked", "This listing was suspended or rejected by an admin", 403)

    sources, target = OWNER_TRANSITIONS[action]
    if listing.status not in sources:
        raise AppError(
            "invalid_transition",
            "This action isn't allowed in the current status",
            409,
            {"status": listing.status, "action": action},
        )
    if action == "relist":
        if await _has_active_orders(db, listing.id):
            raise AppError("active_orders", "The listing still has active orders", 409)
        if listing.quantity_available == 0:
            raise AppError("no_stock", "Increase the quantity before relisting", 409)

    was_published = listing.status == ListingStatus.published
    listing.status = target.value
    if was_published and target != ListingStatus.published:
        await expire_open_offers(db, listing, reason="listing_unavailable")
    await db.commit()
    return listing.id


async def expire_open_offers(
    db: AsyncSession, listing: Listing, reason: str, keep: uuid.UUID | None = None
) -> int:
    """PLAN S4: open offers die when the listing stops accepting them. Caller holds the listing
    lock and commits. Offers are locked after the listing (rule 6 order)."""
    from app.models import OfferEvent  # local import keeps the module graph simple

    stmt = (
        select(Offer)
        .where(Offer.listing_id == listing.id, Offer.status.in_(OPEN_OFFER_STATUSES))
        .with_for_update()
    )
    if keep is not None:
        stmt = stmt.where(Offer.id != keep)
    offers = list(await db.scalars(stmt))
    for offer in offers:
        offer.status = OfferStatus.expired.value
        db.add(OfferEvent(offer_id=offer.id, actor_id=None, action="expire", amount=offer.amount))
        notify(
            db,
            offer.buyer_id,
            "offer_expired",
            f"/offers?id={offer.id}",
            listing_title=listing.title,
            reason=reason,
        )
    return len(offers)


# --- contact ------------------------------------------------------------------------------------


async def contact(db: AsyncSession, actor: User, listing_id: uuid.UUID) -> ContactOut:
    listing = await _visible_listing(db, actor, listing_id)
    statuses = list(
        await db.scalars(
            select(Order.status).where(Order.listing_id == listing.id, Order.buyer_id == actor.id)
        )
    )
    deliveries = list(
        await db.scalars(
            select(DeliveryRequest.status)
            .join(Order, Order.id == DeliveryRequest.order_id)
            .join(
                TransporterProfile, TransporterProfile.id == DeliveryRequest.transporter_profile_id
            )
            .where(Order.listing_id == listing.id, TransporterProfile.user_id == actor.id)
        )
    )
    allowed = perm.can_read_seller_contact(actor, listing, statuses, deliveries)
    perm.ensure_allowed(allowed, "contact_locked")
    row = await db.scalar(select(SellerContact).where(SellerContact.listing_id == listing.id))
    if row is None:
        raise not_found("contact_not_found")
    return ContactOut(
        phone=row.phone,
        exact_location=row.exact_location,
        whatsapp_url=f"https://wa.me/{row.phone}",
    )


# --- views and favorites ----------------------------------------------------------------------


def _ip_hash(ip: str, listing_id: uuid.UUID) -> str:
    """Salted, keyed hash: raw IPs are never stored (PLAN D6)."""
    key = get_settings().jwt_secret.get_secret_value().encode()
    return hmac.new(key, f"view:{listing_id}:{ip}".encode(), hashlib.sha256).hexdigest()


async def record_view(db: AsyncSession, listing_id: uuid.UUID, ip: str) -> bool:
    """Count at most one view per IP per listing per 6 hours. Returns whether it counted."""
    listing = await db.get(Listing, listing_id)
    if listing is None or listing.status not in perm.PUBLIC_LISTING_STATUSES:
        raise not_found("listing_not_found")
    now = datetime.now(UTC)
    ip_hash = _ip_hash(ip, listing_id)
    recent = await db.scalar(
        select(ListingViewDedup.id).where(
            ListingViewDedup.listing_id == listing_id,
            ListingViewDedup.ip_hash == ip_hash,
            ListingViewDedup.viewed_at > now - VIEW_DEDUP_WINDOW,
        )
    )
    if recent is not None:
        return False
    db.add(ListingViewDedup(listing_id=listing_id, ip_hash=ip_hash, viewed_at=now))
    await db.execute(
        update(Listing).where(Listing.id == listing_id).values(views_count=Listing.views_count + 1)
    )
    # Keep the table small: drop this listing's entries that can no longer dedupe anything.
    await db.execute(
        delete(ListingViewDedup).where(
            ListingViewDedup.listing_id == listing_id,
            ListingViewDedup.viewed_at <= now - VIEW_DEDUP_WINDOW,
        )
    )
    await db.commit()
    return True


async def add_favorite(db: AsyncSession, actor: User, listing_id: uuid.UUID) -> None:
    await _visible_listing(db, actor, listing_id)
    exists = await db.scalar(
        select(Favorite.id).where(Favorite.user_id == actor.id, Favorite.listing_id == listing_id)
    )
    if exists is None:
        db.add(Favorite(user_id=actor.id, listing_id=listing_id))
        await db.commit()


async def remove_favorite(db: AsyncSession, actor: User, listing_id: uuid.UUID) -> None:
    await db.execute(
        delete(Favorite).where(Favorite.user_id == actor.id, Favorite.listing_id == listing_id)
    )
    await db.commit()


async def favorites(db: AsyncSession, actor: User) -> list[ListingCard]:
    stmt = (
        _card_query()
        .join(Favorite, and_(Favorite.listing_id == Listing.id, Favorite.user_id == actor.id))
        .order_by(Favorite.created_at.desc())
    )
    rows = await db.execute(stmt)
    return [
        to_card(listing, seller, photo)
        for listing, seller, photo in rows
        if perm.can_read_listing(actor, listing)
    ]
