import uuid
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, EventSeqMixin, IdTimestampMixin, enum_check, enum_column
from app.models.enums import Currency, OrderStatus, PaymentStatus, Species


class Order(IdTimestampMixin, Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("amount > 0 AND amount <= 1000000000", name="amount_range"),
        CheckConstraint("quantity >= 1", name="quantity_positive"),
        CheckConstraint("commission_rate >= 0 AND commission_rate < 1", name="rate_range"),
        CheckConstraint("commission_amount >= 0", name="commission_nonnegative"),
        CheckConstraint("commission_amount + seller_payout = amount", name="payout_sums"),
        CheckConstraint("buyer_id <> seller_id", name="distinct_parties"),
        enum_check("currency", Currency),
        enum_check("species", Species),
        enum_check("status", OrderStatus),
        enum_check("payment_status", PaymentStatus),
        Index("ix_orders_buyer_id", "buyer_id"),
        Index("ix_orders_seller_id", "seller_id"),
        Index("ix_orders_listing_id", "listing_id"),
    )

    order_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    offer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("offers.id", ondelete="RESTRICT"), unique=True, nullable=False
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
    listing_title: Mapped[str] = mapped_column(String(120), nullable=False)
    species: Mapped[str] = enum_column(Species, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = enum_column(Currency, nullable=False)
    delivery_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    status: Mapped[str] = enum_column(
        OrderStatus, nullable=False, server_default=OrderStatus.created.value
    )
    payment_status: Mapped[str] = enum_column(
        PaymentStatus, nullable=False, server_default=PaymentStatus.pending.value
    )
    payment_method: Mapped[str | None] = mapped_column(String(32))
    payment_provider: Mapped[str | None] = mapped_column(String(32))
    commission_rate: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, server_default=text("0.050")
    )
    commission_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    seller_payout: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)


class OrderEvent(EventSeqMixin, IdTimestampMixin, Base):
    __tablename__ = "order_events"
    __table_args__ = (
        enum_check("from_status", OrderStatus, nullable=True),
        enum_check("to_status", OrderStatus),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )  # null = system
    from_status: Mapped[str | None] = enum_column(OrderStatus)
    to_status: Mapped[str] = enum_column(OrderStatus, nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
