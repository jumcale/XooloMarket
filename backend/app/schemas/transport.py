import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.enums import Currency, DeliveryStatus, OrderStatus, Region, Species
from app.schemas.common import Money, Phone

Text120 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
Text200 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Rate = Annotated[Decimal, Field(ge=0, le=1_000_000, max_digits=12, decimal_places=2)]

DeliveryActionName = Literal[
    "quote",
    "accept_quote",
    "schedule_pickup",
    "mark_picked_up",
    "mark_in_transit",
    "mark_delivered",
    "confirm",
    "cancel",
]


class TransporterProfileIn(BaseModel):
    """Owner-editable fields. `verified`, `rating` and `completed_jobs` are server-only."""

    model_config = ConfigDict(extra="forbid")

    business_name: Text120
    owner_name: Text120
    phone: Phone  # shown publicly: listing as a transporter is the owner's choice (SPEC §2)
    vehicle_info: Text200 | None = None
    vehicle_capacity: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None
    ) = None
    service_areas: Annotated[list[Region], Field(min_length=1, max_length=6)]
    base_rate: Rate | None = None
    rate_per_km: Rate | None = None
    currency: Currency = Currency.USD
    active: bool = True


class TransporterOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    business_name: str
    owner_name: str
    phone: str
    vehicle_info: str | None
    vehicle_capacity: str | None
    service_areas: list[Region]
    base_rate: Decimal | None
    rate_per_km: Decimal | None
    currency: Currency
    verified: bool
    rating: Decimal | None
    completed_jobs: int
    active: bool


class DeliveryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transporter_profile_id: uuid.UUID | None = None  # pick one, or leave open to all
    pickup_area: Text200 | None = None  # defaults to the listing's public location
    pickup_region: Region | None = None  # defaults to the listing's region
    destination: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)
    ]
    preferred_date: date | None = None
    special_requirements: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None
    ) = None


class DeliveryActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: DeliveryActionName
    quote_price: Money | None = None
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class DeliveryEventOut(BaseModel):
    from_status: DeliveryStatus | None
    to_status: DeliveryStatus
    actor_id: uuid.UUID | None
    note: str | None
    created_at: datetime


class PickupContact(BaseModel):
    """Only for the assigned transporter while the job is under way (PLAN Q3)."""

    seller_phone: str
    exact_location: str | None
    buyer_phone: str | None


class DeliveryOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    order_number: str
    order_status: OrderStatus
    listing_title: str
    species: Species
    quantity: int
    pickup_area: str
    pickup_region: Region
    destination: str
    preferred_date: date | None
    special_requirements: str | None
    quote_price: Decimal | None
    currency: Currency
    status: DeliveryStatus
    transporter: TransporterOut | None
    my_role: Literal["buyer", "seller", "transporter", "admin", "candidate"]
    pickup_contact: PickupContact | None
    created_at: datetime
    updated_at: datetime | None
    events: list[DeliveryEventOut]
    allowed_actions: list[DeliveryActionName]


class OpenDeliveryOut(BaseModel):
    """What an eligible transporter sees before quoting: no names, phones or exact places."""

    id: uuid.UUID
    species: Species
    quantity: int
    pickup_area: str
    pickup_region: Region
    destination: str
    preferred_date: date | None
    special_requirements: str | None
    currency: Currency
    created_at: datetime
