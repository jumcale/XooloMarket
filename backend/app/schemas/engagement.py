import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models.enums import (
    Currency,
    ProcurementStatus,
    Region,
    ReportStatus,
    ReportTargetType,
    Sex,
    Species,
)
from app.schemas.common import Money, reject_nulls
from app.schemas.listing import ListingCard

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
Text500 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Age = Annotated[Decimal, Field(ge=0, le=60, max_digits=4, decimal_places=1)]
Weight = Annotated[Decimal, Field(gt=0, le=2000, max_digits=7, decimal_places=1)]


# --- procurement --------------------------------------------------------------------------------


class _ProcurementFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _ranges(self) -> "_ProcurementFields":
        for low, high in (("age_min_years", "age_max_years"), ("weight_min_kg", "weight_max_kg")):
            lo, hi = getattr(self, low, None), getattr(self, high, None)
            if lo is not None and hi is not None and lo > hi:
                raise ValueError(f"{low} must be <= {high}")
        return self


class ProcurementCreate(_ProcurementFields):
    company_name: Name
    contact_name: Name
    species: Species
    quantity: Annotated[int, Field(ge=1, le=100_000)]
    sex: Sex | None = None
    age_min_years: Age | None = None
    age_max_years: Age | None = None
    weight_min_kg: Weight | None = None
    weight_max_kg: Weight | None = None
    health_requirements: Text500 | None = None
    origin_region: Region | None = None
    required_date: date | None = None
    budget: Money | None = None  # total, informational (PLAN A8)
    currency: Currency = Currency.USD
    documentation_requirements: Text500 | None = None


class ProcurementUpdate(_ProcurementFields):
    company_name: Name | None = None
    contact_name: Name | None = None
    quantity: Annotated[int, Field(ge=1, le=100_000)] | None = None
    sex: Sex | None = None
    age_min_years: Age | None = None
    age_max_years: Age | None = None
    weight_min_kg: Weight | None = None
    weight_max_kg: Weight | None = None
    health_requirements: Text500 | None = None
    origin_region: Region | None = None
    required_date: date | None = None
    budget: Money | None = None
    documentation_requirements: Text500 | None = None
    # The owner's own bookkeeping (open -> matched -> in_progress -> fulfilled/closed).
    status: ProcurementStatus | None = None

    @model_validator(mode="after")
    def _nulls(self) -> "ProcurementUpdate":
        required = {"company_name", "contact_name", "quantity", "status"}
        reject_nulls(self, set(type(self).model_fields) - required)
        return self


class ProcurementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    company_name: str
    contact_name: str
    species: Species
    quantity: int
    sex: Sex | None
    age_min_years: Decimal | None
    age_max_years: Decimal | None
    weight_min_kg: Decimal | None
    weight_max_kg: Decimal | None
    health_requirements: str | None
    origin_region: Region | None
    required_date: date | None
    budget: Decimal | None
    currency: Currency
    documentation_requirements: str | None
    status: ProcurementStatus
    created_at: datetime
    is_owner: bool = False


class ProcurementMatch(BaseModel):
    listing: ListingCard
    coverage: Decimal  # share of the requested quantity this listing can supply, 0..1


# --- reviews ------------------------------------------------------------------------------------


class ReviewOut(BaseModel):
    id: uuid.UUID
    rating: int
    accuracy: int | None
    condition: int | None
    communication: int | None
    reliability: int | None
    delivery: int | None
    comment: str | None
    reviewer_name: str
    listing_title: str
    created_at: datetime


class ReviewSummary(BaseModel):
    user_id: uuid.UUID
    rating_avg: Decimal | None
    rating_count: int
    subratings: dict[str, Decimal | None]
    recent: list[ReviewOut]


# --- notifications ------------------------------------------------------------------------------


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: str
    params: dict[str, Any]
    link: str | None
    read_at: datetime | None
    created_at: datetime


class NotificationsOut(BaseModel):
    items: list[NotificationOut]
    unread_count: int


class NotificationsReadIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: Annotated[list[uuid.UUID], Field(max_length=200)] | None = None
    all: bool = False

    @model_validator(mode="after")
    def _one_of(self) -> "NotificationsReadIn":
        if not self.all and not self.ids:
            raise ValueError("send ids or all=true")
        return self


# --- reports ------------------------------------------------------------------------------------

ReportReason = Literal[
    "fraud", "misleading", "animal_welfare", "prohibited", "spam", "abuse", "other"
]


class ReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_type: ReportTargetType
    target_id: uuid.UUID
    reason: ReportReason
    details: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reporter_id: uuid.UUID | None
    target_type: ReportTargetType
    target_id: uuid.UUID
    reason: str
    details: str | None
    status: ReportStatus
    admin_note: str | None
    created_at: datetime
