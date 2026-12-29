import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.models.enums import (
    Currency,
    HealthStatus,
    ListingStatus,
    PriceType,
    Purpose,
    Region,
    SellerType,
    Sex,
    Species,
)
from app.schemas.common import Money, Phone, reject_nulls

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=3000)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]


def _https(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if not value.startswith("https://") or any(c.isspace() for c in value):
        raise ValueError("video link must be an https:// URL")  # PLAN A7
    return value


VideoUrl = Annotated[str | None, Field(default=None, max_length=500), AfterValidator(_https)]
Age = Annotated[Decimal, Field(ge=0, le=60, max_digits=4, decimal_places=1)]
Weight = Annotated[Decimal, Field(gt=0, le=2000, max_digits=7, decimal_places=1)]
PhotoKeys = Annotated[list[str], Field(max_length=8)]


# --- requests ---------------------------------------------------------------------------------


class ListingCreate(BaseModel):
    """What a seller submits. Owner, status, verification flags, marketplace ID and stock are
    decided by the server (CLAUDE.md rule 1)."""

    model_config = ConfigDict(extra="forbid")

    seller_type: SellerType
    title: Title
    species: Species
    breed: ShortText | None = None
    sex: Sex
    age_years: Age | None = None
    weight_kg: Weight | None = None
    color: ShortText | None = None
    health_status: HealthStatus = HealthStatus.unknown
    purpose: Purpose
    quantity: Annotated[int, Field(ge=1, le=10_000)]
    description: Description = ""
    price: Money
    currency: Currency
    price_type: PriceType
    region: Region
    district: ShortText
    public_location: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None
    ) = None
    video_url: VideoUrl = None
    delivery_available: bool = False
    contact_phone: Phone
    exact_location: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None
    ) = None
    photo_keys: PhotoKeys = []
    publish: bool = False


class ListingUpdate(BaseModel):
    """Partial update. `photo_keys`, when sent, replaces the photo list in that order."""

    model_config = ConfigDict(extra="forbid")

    seller_type: SellerType | None = None
    title: Title | None = None
    breed: ShortText | None = None
    sex: Sex | None = None
    age_years: Age | None = None
    weight_kg: Weight | None = None
    color: ShortText | None = None
    health_status: HealthStatus | None = None
    purpose: Purpose | None = None
    quantity: Annotated[int, Field(ge=1, le=10_000)] | None = None
    description: Description | None = None
    price: Money | None = None
    price_type: PriceType | None = None
    region: Region | None = None
    district: ShortText | None = None
    public_location: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None
    ) = None
    video_url: VideoUrl = None
    delivery_available: bool | None = None
    contact_phone: Phone | None = None
    exact_location: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None
    ) = None
    photo_keys: PhotoKeys | None = None

    @model_validator(mode="after")
    def _nulls(self) -> "ListingUpdate":
        optional = {"breed", "age_years", "weight_kg", "color"}
        reject_nulls(self, optional | {"public_location", "video_url", "exact_location"})
        return self


ListingAction = Literal["publish", "unpublish", "mark_sold", "expire", "relist"]


class ListingStatusIn(BaseModel):
    action: ListingAction


ListingSort = Literal["newest", "price_asc", "price_desc", "relevance"]


# --- responses --------------------------------------------------------------------------------


class SellerSummary(BaseModel):
    id: uuid.UUID
    full_name: str
    phone_verified: bool
    identity_verified: bool
    business_verified: bool
    rating_avg: Decimal | None = None
    rating_count: int = 0


class PhotoOut(BaseModel):
    storage_key: str
    url: str
    thumb_url: str
    position: int
    width: int
    height: int


class ListingCard(BaseModel):
    id: uuid.UUID
    marketplace_id: str
    title: str
    species: Species
    breed: str | None
    sex: Sex
    age_years: Decimal | None
    weight_kg: Decimal | None
    quantity_available: int
    price: Decimal
    currency: Currency
    price_type: PriceType
    region: Region
    district: str
    public_location: str | None
    status: ListingStatus
    seller_type: SellerType
    health_status: HealthStatus
    veterinarian_verified: bool
    inspection_completed: bool
    documents_uploaded: bool
    delivery_available: bool
    featured: bool
    views_count: int
    thumb_url: str | None
    seller: SellerSummary
    created_at: datetime


class PricePoint(BaseModel):
    price: Decimal
    note: str | None
    created_at: datetime


class MyListing(ListingCard):
    """A row in the seller's own list, whatever its status."""

    quantity: int
    allowed_status_actions: list[ListingAction]


class ListingDetail(ListingCard):
    quantity: int
    color: str | None
    purpose: Purpose
    description: str
    video_url: str | None
    photos: list[PhotoOut]
    price_history: list[PricePoint]
    is_owner: bool
    allowed_status_actions: list[ListingAction]


class ContactOut(BaseModel):
    phone: str
    exact_location: str | None
    whatsapp_url: str


class UploadOut(BaseModel):
    storage_key: str
    url: str
    thumb_url: str
    width: int
    height: int
