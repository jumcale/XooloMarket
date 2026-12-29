import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

from app.models.enums import Currency, ListingStatus, ReportStatus, Role
from app.schemas.common import reject_nulls

Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]


class AdminOverview(BaseModel):
    gmv: dict[Currency, Decimal]  # completed orders, per currency (PLAN D4)
    commission: dict[Currency, Decimal]
    listings_by_status: dict[str, int]
    orders_by_status: dict[str, int]
    open_reports: int
    active_users: int
    transporters_pending_verification: int


class AdminListingPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ListingStatus | None = None  # admins may set any status (SPEC §5), see PLAN S13
    veterinarian_verified: bool | None = None
    inspection_completed: bool | None = None
    documents_uploaded: bool | None = None
    featured: bool | None = None


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    role: Role
    is_active: bool
    deleted_at: datetime | None
    phone_verified: bool
    identity_verified: bool
    business_verified: bool
    created_at: datetime


class AdminUserPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone_verified: bool | None = None
    identity_verified: bool | None = None
    business_verified: bool | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _nulls(self) -> "AdminUserPatch":
        reject_nulls(self, set())
        return self


class AdminReportPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ReportStatus
    admin_note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = (
        None
    )


class AdminTransporterPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verified: bool | None = None
    active: bool | None = None

    @model_validator(mode="after")
    def _nulls(self) -> "AdminTransporterPatch":
        reject_nulls(self, set())
        return self


class ResolveDisputeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["completed", "cancelled"]
    note: Note


class DeleteAccountIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: Literal["DELETE"]
