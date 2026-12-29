import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Sequence,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdTimestampMixin, enum_check, enum_column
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

# PLAN D11: one global sequence feeds XLM-{SPECIES}-{000123}.
listing_marketplace_seq = Sequence("listing_marketplace_seq", start=1, metadata=Base.metadata)

# PLAN D8: 'simple' config (PostgreSQL has no Somali dictionary).
_SEARCH_EXPR = (
    "to_tsvector('simple'::regconfig, "
    "coalesce(title, '') || ' ' || coalesce(breed, '') || ' ' || "
    "coalesce(description, '') || ' ' || coalesce(district, ''))"
)


class Listing(IdTimestampMixin, Base):
    __tablename__ = "listings"
    __table_args__ = (
        CheckConstraint("quantity >= 1", name="quantity_positive"),
        CheckConstraint(
            "quantity_available >= 0 AND quantity_available <= quantity",
            name="quantity_available_range",
        ),
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint("char_length(description) <= 3000", name="description_length"),
        CheckConstraint("age_years IS NULL OR age_years >= 0", name="age_nonnegative"),
        CheckConstraint("weight_kg IS NULL OR weight_kg > 0", name="weight_positive"),
        CheckConstraint("views_count >= 0", name="views_nonnegative"),
        CheckConstraint("video_url IS NULL OR video_url LIKE 'https://%'", name="video_url_https"),
        enum_check("seller_type", SellerType),
        enum_check("species", Species),
        enum_check("sex", Sex),
        enum_check("health_status", HealthStatus),
        enum_check("purpose", Purpose),
        enum_check("currency", Currency),
        enum_check("price_type", PriceType),
        enum_check("region", Region),
        enum_check("status", ListingStatus),
        Index("ix_listings_status_species_region", "status", "species", "region"),
        Index("ix_listings_price", "price"),
        Index("ix_listings_seller_id", "seller_id"),
        Index("ix_listings_search_vector", "search_vector", postgresql_using="gin"),
    )

    marketplace_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    seller_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    seller_name_snapshot: Mapped[str] = mapped_column(String(120), nullable=False)
    seller_type: Mapped[str] = enum_column(SellerType, nullable=False)

    title: Mapped[str] = mapped_column(String(120), nullable=False)
    species: Mapped[str] = enum_column(Species, nullable=False)
    breed: Mapped[str | None] = mapped_column(String(80))
    sex: Mapped[str] = enum_column(Sex, nullable=False)
    age_years: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(7, 1))
    color: Mapped[str | None] = mapped_column(String(60))
    health_status: Mapped[str] = enum_column(
        HealthStatus, nullable=False, server_default=HealthStatus.unknown.value
    )
    purpose: Mapped[str] = enum_column(Purpose, nullable=False)

    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_available: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = enum_column(Currency, nullable=False)
    price_type: Mapped[str] = enum_column(PriceType, nullable=False)

    region: Mapped[str] = enum_column(Region, nullable=False)
    district: Mapped[str] = mapped_column(String(40), nullable=False)
    public_location: Mapped[str | None] = mapped_column(String(120))
    video_url: Mapped[str | None] = mapped_column(String(500))

    status: Mapped[str] = enum_column(
        ListingStatus, nullable=False, server_default=ListingStatus.draft.value
    )
    veterinarian_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    inspection_completed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    documents_uploaded: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    delivery_available: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    featured: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    views_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed(_SEARCH_EXPR, persisted=True), nullable=True
    )


class ListingPhoto(IdTimestampMixin, Base):
    __tablename__ = "listing_photos"
    __table_args__ = (
        UniqueConstraint("listing_id", "position", name="uq_listing_photos_listing_position"),
        CheckConstraint("position >= 0 AND position < 8", name="position_range"),
    )

    listing_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("listings.id", ondelete="CASCADE"), nullable=False
    )
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)


class ListingPriceHistory(IdTimestampMixin, Base):
    __tablename__ = "listing_price_history"
    __table_args__ = (CheckConstraint("price > 0", name="price_positive"),)

    listing_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("listings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    note: Mapped[str | None] = mapped_column(String(200))


class SellerContact(IdTimestampMixin, Base):
    """Private: returned only by GET /listings/{id}/contact under the unlock rule (CLAUDE.md #5)."""

    __tablename__ = "seller_contacts"
    __table_args__ = (CheckConstraint("phone ~ '^[0-9]{8,15}$'", name="phone_digits"),)

    listing_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("listings.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    phone: Mapped[str] = mapped_column(String(15), nullable=False)
    exact_location: Mapped[str | None] = mapped_column(String(300))


class ListingViewDedup(Base):
    """PLAN D6: one row per (listing, salted IP hash) view; used to dedupe within 6 hours."""

    __tablename__ = "listing_view_dedup"
    __table_args__ = (Index("ix_listing_view_dedup_lookup", "listing_id", "ip_hash", "viewed_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    listing_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("listings.id", ondelete="CASCADE"), nullable=False
    )
    ip_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    viewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
