import uuid
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status

from app.api.deps import CurrentUser, DbSession, OptionalUser
from app.core.ratelimit import client_ip
from app.models.enums import Currency, Region, Species
from app.schemas.common import Page
from app.schemas.listing import (
    ContactOut,
    ListingCard,
    ListingCreate,
    ListingDetail,
    ListingSort,
    ListingStatusIn,
    ListingUpdate,
)
from app.schemas.trade import OfferCreate, OfferOut
from app.services import listings as svc
from app.services import offers as offer_svc
from app.services import trade_views

router = APIRouter(prefix="/listings", tags=["listings"])


@router.get("")
async def browse(
    db: DbSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    species: Species | None = None,
    region: Region | None = None,
    district: Annotated[str | None, Query(max_length=40)] = None,
    max_price: Annotated[Decimal | None, Query(gt=0)] = None,
    currency: Currency | None = None,
    verified_only: bool = False,
    delivery: bool | None = None,
    sort: ListingSort = "newest",
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> Page[ListingCard]:
    filters = svc.BrowseFilters(
        q=q.strip() or None if q else None,
        species=species, region=region, district=district, max_price=max_price,
        currency=currency, verified_only=verified_only, delivery=delivery, sort=sort,
        page=page, limit=limit,
    )  # fmt: skip
    items, total = await svc.browse(db, filters)
    return Page(items=items, page=page, limit=limit, total=total)


@router.get("/featured")
async def featured(db: DbSession) -> list[ListingCard]:
    return await svc.featured(db)


@router.get("/{listing_id}")
async def detail(listing_id: uuid.UUID, db: DbSession, user: OptionalUser) -> ListingDetail:
    return await svc.detail(db, user, listing_id)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create(body: ListingCreate, db: DbSession, user: CurrentUser) -> ListingDetail:
    listing_id = await svc.create(db, user, body)
    return await svc.detail(db, user, listing_id)


@router.patch("/{listing_id}")
async def update(
    listing_id: uuid.UUID, body: ListingUpdate, db: DbSession, user: CurrentUser
) -> ListingDetail:
    await svc.update_listing(db, user, listing_id, body)
    return await svc.detail(db, user, listing_id)


@router.post("/{listing_id}/status")
async def change_status(
    listing_id: uuid.UUID, body: ListingStatusIn, db: DbSession, user: CurrentUser
) -> ListingDetail:
    await svc.change_status(db, user, listing_id, body.action)
    return await svc.detail(db, user, listing_id)


@router.post("/{listing_id}/view", status_code=status.HTTP_204_NO_CONTENT)
async def record_view(listing_id: uuid.UUID, request: Request, db: DbSession) -> Response:
    await svc.record_view(db, listing_id, client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{listing_id}/contact")
async def contact(listing_id: uuid.UUID, db: DbSession, user: CurrentUser) -> ContactOut:
    return await svc.contact(db, user, listing_id)


@router.put("/{listing_id}/favorite", status_code=status.HTTP_204_NO_CONTENT)
async def add_favorite(listing_id: uuid.UUID, db: DbSession, user: CurrentUser) -> Response:
    await svc.add_favorite(db, user, listing_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{listing_id}/favorite", status_code=status.HTTP_204_NO_CONTENT)
async def remove_favorite(listing_id: uuid.UUID, db: DbSession, user: CurrentUser) -> Response:
    await svc.remove_favorite(db, user, listing_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{listing_id}/offers", status_code=status.HTTP_201_CREATED)
async def create_offer(
    listing_id: uuid.UUID, body: OfferCreate, db: DbSession, user: CurrentUser
) -> OfferOut:
    offer_id = await offer_svc.create(db, user, listing_id, body)
    return await trade_views.get_offer(db, user, offer_id)
