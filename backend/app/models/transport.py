import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, EventSeqMixin, IdTimestampMixin, enum_check, enum_column
from app.models.enums import Currency, DeliveryStatus, Region


class TransporterProfile(IdTimestampMixin, Base):
    __tablename__ = "transporter_profiles"
    __table_args__ = (
        CheckConstraint("phone ~ '^[0-9]{8,15}$'", name="phone_digits"),
        CheckConstraint("base_rate IS NULL OR base_rate >= 0", name="base_rate_nonnegative"),
        CheckConstraint("rate_per_km IS NULL OR rate_per_km >= 0", name="rate_nonnegative"),
        CheckConstraint("rating IS NULL OR (rating >= 1 AND rating <= 5)", name="rating_range"),
        CheckConstraint("completed_jobs >= 0", name="jobs_nonnegative"),
        # PLAN D9: service areas are region slugs, matched against delivery pickup_region.
        CheckConstraint(
            "service_areas <@ ARRAY['awdal','sanaag','sool','togdheer','maroodi_jeex','saaxil']"
            "::varchar[]",
            name="service_areas_valid",
        ),
        enum_check("currency", Currency),
        Index("ix_transporter_profiles_service_areas", "service_areas", postgresql_using="gin"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    business_name: Mapped[str] = mapped_column(String(120), nullable=False)
    owner_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(15), nullable=False)  # public by the owner's choice
    vehicle_info: Mapped[str | None] = mapped_column(String(200))
    vehicle_capacity: Mapped[str | None] = mapped_column(String(100))
    service_areas: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), nullable=False, server_default=text("'{}'::varchar[]")
    )
    base_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    rate_per_km: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    # Not in SPEC §2: rates need a currency like every other amount (PLAN D13).
    currency: Mapped[str] = enum_column(Currency, nullable=False, server_default="USD")
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    rating: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    completed_jobs: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))


class DeliveryRequest(IdTimestampMixin, Base):
    __tablename__ = "delivery_requests"
    __table_args__ = (
        CheckConstraint(
            "quote_price IS NULL OR (quote_price > 0 AND quote_price <= 1000000000)",
            name="quote_range",
        ),
        enum_check("pickup_region", Region),
        enum_check("currency", Currency),
        enum_check("status", DeliveryStatus),
        # SPEC §2: order_id unique among active (non-cancelled) requests.
        Index(
            "uq_delivery_requests_active_order",
            "order_id",
            unique=True,
            postgresql_where=text("status <> 'cancelled'"),
        ),
        Index("ix_delivery_requests_transporter", "transporter_profile_id"),
        Index("ix_delivery_requests_open", "status", "pickup_region"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    transporter_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("transporter_profiles.id", ondelete="SET NULL")
    )
    pickup_area: Mapped[str] = mapped_column(String(200), nullable=False)
    pickup_region: Mapped[str] = enum_column(Region, nullable=False)  # PLAN D9
    destination: Mapped[str] = mapped_column(String(200), nullable=False)
    preferred_date: Mapped[date | None] = mapped_column(Date)
    special_requirements: Mapped[str | None] = mapped_column(String(500))
    quote_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = enum_column(Currency, nullable=False)
    status: Mapped[str] = enum_column(
        DeliveryStatus, nullable=False, server_default=DeliveryStatus.requested.value
    )


class DeliveryEvent(EventSeqMixin, IdTimestampMixin, Base):
    __tablename__ = "delivery_events"
    __table_args__ = (
        enum_check("from_status", DeliveryStatus, nullable=True),
        enum_check("to_status", DeliveryStatus),
    )

    delivery_request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("delivery_requests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    from_status: Mapped[str | None] = enum_column(DeliveryStatus)
    to_status: Mapped[str] = enum_column(DeliveryStatus, nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
