"""Procurement, reviews, notifications, reports, dashboard, market prices, AI text, account."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, DbSession, OptionalUser
from app.models.enums import Region, Species
from app.schemas.admin import DeleteAccountIn
from app.schemas.engagement import (
    NotificationsOut,
    NotificationsReadIn,
    ProcurementCreate,
    ProcurementMatch,
    ProcurementOut,
    ProcurementUpdate,
    ReportCreate,
    ReportOut,
    ReviewSummary,
)
from app.schemas.insights import AiTextIn, AiTextOut, DashboardOut, MarketPricesOut
from app.schemas.user import MeOut, MeUpdate
from app.services import account, engagement, insights

router = APIRouter()


# --- procurement ---------------------------------------------------------------------------------


@router.get("/procurement", tags=["procurement"])
async def list_procurement(
    db: DbSession, user: OptionalUser, species: Species | None = None, mine: bool = False
) -> list[ProcurementOut]:
    return await engagement.list_procurement(db, user, species, mine)


@router.post("/procurement", status_code=status.HTTP_201_CREATED, tags=["procurement"])
async def create_procurement(
    body: ProcurementCreate, db: DbSession, user: CurrentUser
) -> ProcurementOut:
    return await engagement.create_procurement(db, user, body)


@router.get("/procurement/{request_id}", tags=["procurement"])
async def get_procurement(
    request_id: uuid.UUID, db: DbSession, user: OptionalUser
) -> ProcurementOut:
    return await engagement.get_procurement(db, user, request_id)


@router.patch("/procurement/{request_id}", tags=["procurement"])
async def update_procurement(
    request_id: uuid.UUID, body: ProcurementUpdate, db: DbSession, user: CurrentUser
) -> ProcurementOut:
    return await engagement.update_procurement(db, user, request_id, body)


@router.get("/procurement/{request_id}/matches", tags=["procurement"])
async def procurement_matches(
    request_id: uuid.UUID, db: DbSession, user: OptionalUser
) -> list[ProcurementMatch]:
    return await engagement.matches(db, user, request_id)


# --- reviews, notifications, reports -------------------------------------------------------------


@router.get("/users/{user_id}/reviews", tags=["reviews"])
async def user_reviews(user_id: uuid.UUID, db: DbSession) -> ReviewSummary:
    return await engagement.user_reviews(db, user_id)


@router.get("/me/notifications", tags=["notifications"])
async def my_notifications(
    db: DbSession,
    user: CurrentUser,
    unread_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> NotificationsOut:
    return await engagement.my_notifications(db, user, unread_only, limit)


@router.post("/me/notifications/read", tags=["notifications"])
async def read_notifications(
    body: NotificationsReadIn, db: DbSession, user: CurrentUser
) -> dict[str, int]:
    return {"updated": await engagement.mark_read(db, user, body)}


@router.post("/reports", status_code=status.HTTP_201_CREATED, tags=["reports"])
async def create_report(body: ReportCreate, db: DbSession, user: CurrentUser) -> ReportOut:
    return await engagement.create_report(db, user, body)


@router.get("/me/reports", tags=["reports"])
async def my_reports(db: DbSession, user: CurrentUser) -> list[ReportOut]:
    return await engagement.my_reports(db, user)


# --- dashboard, market, AI -----------------------------------------------------------------------


@router.get("/me/dashboard", tags=["dashboard"])
async def dashboard(db: DbSession, user: CurrentUser) -> DashboardOut:
    return await insights.dashboard(db, user)


@router.get("/market/prices", tags=["market"])
async def market_prices(
    db: DbSession,
    region: Region | None = None,
    months: Annotated[int, Query(ge=1, le=24)] = 6,
) -> MarketPricesOut:
    return await insights.market_prices(db, region, months)


@router.post("/listings/ai-text", tags=["listings"])
async def ai_text(body: AiTextIn, db: DbSession, user: CurrentUser) -> AiTextOut:
    return await insights.ai_listing_text(db, user, body)


# --- account -------------------------------------------------------------------------------------


@router.patch("/me", tags=["account"])
async def update_me(body: MeUpdate, db: DbSession, user: CurrentUser) -> MeOut:
    return MeOut.model_validate(await account.update_profile(db, user, body))


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT, tags=["account"])
async def delete_me(body: DeleteAccountIn, db: DbSession, user: CurrentUser) -> Response:
    await account.delete_account(db, user)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie("xm_refresh", path="/api/v1/auth")
    return response
