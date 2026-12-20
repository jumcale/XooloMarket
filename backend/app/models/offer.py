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
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, EventSeqMixin, IdTimestampMixin, enum_check, enum_column
from app.models.enums import Currency, OfferStatus


class Offer(IdTimestampMixin, Base):
    __tablename__ = "offers"
    __table_args__ = (
        CheckConstraint("amount > 0 AND amount <= 1000000000", name="amount_range"),
        CheckConstraint(
            "counter_amount IS NULL OR (counter_amount > 0 AND counter_amount <= 1000000000)",
            name="counter_amount_range",
        ),
        CheckConstraint("quantity >= 1", name="quantity_positive"),
        CheckConstraint("buyer_id <> seller_id", name="not_own_listing"),
        CheckConstraint("message IS NULL OR char_length(message) <= 500", name="message_length"),
        enum_check("currency", Currency),
        enum_check("status", OfferStatus),
        # SPEC §2: one open offer per buyer per listing.
        Index(
            "uq_offers_one_open_per_buyer",
            "listing_id",
            "buyer_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'countered')"),
        ),
        Index("ix_offers_buyer_id", "buyer_id"),
        Index("ix_offers_seller_id", "seller_id"),
    )

    listing_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("listings.id", ondelete="RESTRICT"), nullable=False
    )
    buyer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    seller_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)  # total for quantity
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = enum_column(Currency, nullable=False)
    message: Mapped[str | None] = mapped_column(String(500))
    desired_date: Mapped[date | None] = mapped_column(Date)
    delivery_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    status: Mapped[str] = enum_column(
        OfferStatus, nullable=False, server_default=OfferStatus.pending.value
    )
    counter_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))  # total (PLAN S12)
    # orders.offer_id also points back here; use_alter breaks the create-table cycle.
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("orders.id", ondelete="SET NULL", use_alter=True)
    )


class OfferEvent(EventSeqMixin, IdTimestampMixin, Base):
    __tablename__ = "offer_events"

    offer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("offers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
