from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.enums import Currency, HealthStatus, Lang, Purpose, Region, Sex, Species


class DashboardOut(BaseModel):
    listings_by_status: dict[str, int]
    open_offers_received: int
    open_offers_sent: int
    orders_as_buyer: dict[str, int]
    orders_as_seller: dict[str, int]
    active_orders: int
    revenue: dict[Currency, Decimal]  # seller payout on completed orders, per currency
    favorites: int
    unread_notifications: int
    transport_jobs_by_status: dict[str, int] | None  # only for users with a transporter profile


class MarketPriceRow(BaseModel):
    species: Species
    region: Region
    currency: Currency
    month: str  # YYYY-MM, Somaliland time
    avg_price: Decimal
    min_price: Decimal
    max_price: Decimal
    sample_count: int


class MarketPricesOut(BaseModel):
    data_type: Literal["asking"]  # asking prices from listings, not sale prices (rule 8)
    region: Region | None
    months: int
    generated_at: datetime
    rows: list[MarketPriceRow]


class AiTextIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lang: Lang = Lang.so
    species: Species
    breed: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] | None = None
    sex: Sex | None = None
    age_years: Annotated[Decimal, Field(ge=0, le=60)] | None = None
    weight_kg: Annotated[Decimal, Field(gt=0, le=2000)] | None = None
    purpose: Purpose | None = None
    quantity: Annotated[int, Field(ge=1, le=10_000)] | None = None
    region: Region | None = None
    district: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    health_status: HealthStatus | None = None
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class AiTextOut(BaseModel):
    title_en: str
    title_so: str
    description_en: str
    description_so: str
    remaining_today: int
