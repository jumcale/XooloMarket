import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import AdminUser, DbSession
from app.models.enums import ListingStatus, OrderStatus, ReportStatus
from app.schemas.admin import (
    AdminListingPatch,
    AdminOverview,
    AdminReportPatch,
    AdminTransporterPatch,
    AdminUserOut,
    AdminUserPatch,
    ResolveDisputeIn,
)
from app.schemas.common import Page
from app.schemas.engagement import ReportOut
from app.schemas.listing import ListingCard, ListingDetail
from app.schemas.trade import OrderOut
from app.schemas.transport import TransporterOut
from app.services import admin as svc
from app.services import listings as listing_svc
from app.services import trade_views

router = APIRouter(prefix="/admin", tags=["admin"])

PageNo = Annotated[int, Query(ge=1, le=1000)]
Limit = Annotated[int, Query(ge=1, le=50)]


@router.get("/overview")
async def overview(db: DbSession, admin: AdminUser) -> AdminOverview:
    return await svc.overview(db, admin)


@router.get("/listings")
async def listings(
    db: DbSession,
    admin: AdminUser,
    status_: Annotated[ListingStatus | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    page: PageNo = 1,
    limit: Limit = 20,
) -> Page[ListingCard]:
    items, total = await svc.list_listings(db, admin, status_, q, page, limit)
    return Page(items=items, page=page, limit=limit, total=total)


@router.patch("/listings/{listing_id}")
async def patch_listing(
    listing_id: uuid.UUID, body: AdminListingPatch, db: DbSession, admin: AdminUser
) -> ListingDetail:
    await svc.patch_listing(db, admin, listing_id, body)
    return await listing_svc.detail(db, admin, listing_id)


@router.get("/users")
async def users(
    db: DbSession,
    admin: AdminUser,
    q: Annotated[str | None, Query(max_length=100)] = None,
    page: PageNo = 1,
    limit: Limit = 20,
) -> Page[AdminUserOut]:
    items, total = await svc.list_users(db, admin, q, page, limit)
    return Page(items=items, page=page, limit=limit, total=total)


@router.patch("/users/{user_id}")
async def patch_user(
    user_id: uuid.UUID, body: AdminUserPatch, db: DbSession, admin: AdminUser
) -> AdminUserOut:
    return await svc.patch_user(db, admin, user_id, body)


@router.get("/reports")
async def reports(
    db: DbSession,
    admin: AdminUser,
    status_: Annotated[ReportStatus | None, Query(alias="status")] = None,
) -> list[ReportOut]:
    return await svc.list_reports(db, admin, status_)


@router.patch("/reports/{report_id}")
async def patch_report(
    report_id: uuid.UUID, body: AdminReportPatch, db: DbSession, admin: AdminUser
) -> ReportOut:
    return await svc.patch_report(db, admin, report_id, body)


@router.get("/transporters")
async def transporters(db: DbSession, admin: AdminUser) -> list[TransporterOut]:
    return await svc.list_transporters(db, admin)


@router.patch("/transporters/{profile_id}")
async def patch_transporter(
    profile_id: uuid.UUID, body: AdminTransporterPatch, db: DbSession, admin: AdminUser
) -> TransporterOut:
    return await svc.patch_transporter(db, admin, profile_id, body)


@router.get("/orders")
async def orders(
    db: DbSession,
    admin: AdminUser,
    status_: Annotated[OrderStatus | None, Query(alias="status")] = None,
) -> list[OrderOut]:
    return await svc.list_orders(db, admin, status_)


@router.post("/orders/{order_id}/resolve")
async def resolve(
    order_id: uuid.UUID, body: ResolveDisputeIn, db: DbSession, admin: AdminUser
) -> OrderOut:
    await svc.resolve_dispute(db, admin, order_id, body)
    return await trade_views.get_order(db, admin, order_id)
