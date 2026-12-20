import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdTimestampMixin, enum_check, enum_column
from app.models.enums import Currency, ProcurementStatus, Region, Sex, Species


class ProcurementRequest(IdTimestampMixin, Base):
    __tablename__ = "procurement_requests"
    __table_args__ = (
        CheckConstraint("quantity >= 1", name="quantity_positive"),
        CheckConstraint(
            "age_min_years IS NULL OR age_max_years IS NULL OR age_min_years <= age_max_years",
            name="age_range",
        ),
        CheckConstraint(
            "weight_min_kg IS NULL OR weight_max_kg IS NULL OR weight_min_kg <= weight_max_kg",
            name="weight_range",
        ),
        CheckConstraint("budget IS NULL OR budget > 0", name="budget_positive"),
        enum_check("species", Species),
        enum_check("sex", Sex, nullable=True),
        enum_check("origin_region", Region, nullable=True),
        enum_check("currency", Currency),
        enum_check("status", ProcurementStatus),
        Index("ix_procurement_requests_status_species", "status", "species"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_name: Mapped[str] = mapped_column(String(120), nullable=False)
    contact_name: Mapped[str] = mapped_column(String(120), nullable=False)
    species: Mapped[str] = enum_column(Species, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    sex: Mapped[str | None] = enum_column(Sex)
    age_min_years: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    age_max_years: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    weight_min_kg: Mapped[Decimal | None] = mapped_column(Numeric(7, 1))
    weight_max_kg: Mapped[Decimal | None] = mapped_column(Numeric(7, 1))
    health_requirements: Mapped[str | None] = mapped_column(String(500))
    origin_region: Mapped[str | None] = enum_column(Region)
    required_date: Mapped[date | None] = mapped_column(Date)
    budget: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))  # total, informational (A8)
    currency: Mapped[str] = enum_column(Currency, nullable=False)
    documentation_requirements: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = enum_column(
        ProcurementStatus, nullable=False, server_default=ProcurementStatus.open.value
    )
