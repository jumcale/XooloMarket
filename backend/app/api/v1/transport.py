import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession
from app.models.enums import Region
from app.schemas.transport import (
    DeliveryActionIn,
    DeliveryCreate,
    DeliveryOut,
    OpenDeliveryOut,
    TransporterOut,
    TransporterProfileIn,
)
from app.services import transport as svc

router = APIRouter(tags=["transport"])


@router.get("/transporters")
async def list_transporters(db: DbSession, region: Region | None = None) -> list[TransporterOut]:
    return await svc.list_transporters(db, region)


@router.get("/me/transporter-profile")
async def get_my_profile(db: DbSession, user: CurrentUser) -> TransporterOut | None:
    profile = await svc.my_profile(db, user)
    return svc.profile_out(profile) if profile else None


@router.put("/me/transporter-profile")
async def put_my_profile(
    body: TransporterProfileIn, db: DbSession, user: CurrentUser
) -> TransporterOut:
    return await svc.upsert_profile(db, user, body)


@router.post("/orders/{order_id}/delivery-requests", status_code=status.HTTP_201_CREATED)
async def create_delivery(
    order_id: uuid.UUID, body: DeliveryCreate, db: DbSession, user: CurrentUser
) -> DeliveryOut:
    request_id = await svc.create(db, user, order_id, body)
    return await svc.detail(db, user, request_id)


@router.get("/me/delivery-requests")
async def my_deliveries(
    db: DbSession,
    user: CurrentUser,
    as_: Annotated[Literal["buyer", "seller", "transporter"] | None, Query(alias="as")] = None,
) -> list[DeliveryOut]:
    return await svc.my_requests(db, user, as_)


@router.get("/delivery-requests/open")
async def open_deliveries(db: DbSession, user: CurrentUser) -> list[OpenDeliveryOut]:
    return await svc.open_requests(db, user)


@router.get("/delivery-requests/{request_id}")
async def get_delivery(request_id: uuid.UUID, db: DbSession, user: CurrentUser) -> DeliveryOut:
    return await svc.detail(db, user, request_id)


@router.post("/delivery-requests/{request_id}/actions")
async def delivery_action(
    request_id: uuid.UUID, body: DeliveryActionIn, db: DbSession, user: CurrentUser
) -> DeliveryOut:
    await svc.act(db, user, request_id, body.action, body.quote_price, body.note)
    return await svc.detail(db, user, request_id)
