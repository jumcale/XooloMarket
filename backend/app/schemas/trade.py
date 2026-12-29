"""Offers and orders. Requests carry an *action*; the server computes statuses and money."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.enums import Currency, OfferStatus, OrderStatus, PaymentStatus, Species
from app.schemas.common import Money

OfferActionName = Literal["accept", "reject", "counter", "withdraw", "withdraw_counter"]
OrderActionName = Literal[
    "pay_demo",
    "mark_collected",
    "mark_in_transit",
    "mark_delivered",
    "confirm_receipt",
    "complete_with_review",
    "cancel",
    "dispute",
]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Rating = Annotated[int, Field(ge=1, le=5)]


class OfferCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: Annotated[int, Field(ge=1)]
    amount: Money  # total for `quantity` (SPEC §2)
    message: Note | None = None
    desired_date: date | None = None
    delivery_required: bool = False


class OfferActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: OfferActionName
    counter_amount: Money | None = None


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: Rating
    accuracy: Rating | None = None
    condition: Rating | None = None
    communication: Rating | None = None
    reliability: Rating | None = None
    delivery: Rating | None = None
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None


class OrderActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: OrderActionName
    note: Note | None = None
    review: ReviewIn | None = None  # only with complete_with_review; optional there (PLAN S1)


class PartyOut(BaseModel):
    id: uuid.UUID
    full_name: str


class ListingRef(BaseModel):
    id: uuid.UUID
    marketplace_id: str
    title: str
    species: Species
    thumb_url: str | None


class OfferEventOut(BaseModel):
    action: str
    actor_id: uuid.UUID | None
    amount: Decimal | None
    created_at: datetime


class OfferOut(BaseModel):
    id: uuid.UUID
    listing: ListingRef
    buyer: PartyOut
    seller: PartyOut
    amount: Decimal
    quantity: int
    currency: Currency
    message: str | None
    desired_date: date | None
    delivery_required: bool
    status: OfferStatus
    counter_amount: Decimal | None
    order_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime | None
    events: list[OfferEventOut]
    allowed_actions: list[OfferActionName]


class OrderEventOut(BaseModel):
    from_status: OrderStatus | None
    to_status: OrderStatus
    actor_id: uuid.UUID | None
    note: str | None
    created_at: datetime


class OrderOut(BaseModel):
    id: uuid.UUID
    order_number: str
    listing: ListingRef
    buyer: PartyOut
    seller: PartyOut
    quantity: int
    amount: Decimal
    currency: Currency
    delivery_required: bool
    status: OrderStatus
    payment_status: PaymentStatus
    payment_method: str | None
    payment_provider: str | None
    commission_rate: Decimal
    commission_amount: Decimal
    seller_payout: Decimal
    has_active_delivery: bool
    reviewed: bool
    created_at: datetime
    updated_at: datetime | None
    events: list[OrderEventOut]
    allowed_actions: list[OrderActionName]


RoleFilter = Literal["buyer", "seller"]
