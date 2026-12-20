"""Reviews, favorites, notifications, reports and the AI quota counter."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdTimestampMixin, enum_check, enum_column
from app.models.enums import ReportStatus, ReportTargetType, ReviewerRole

_SUBRATINGS = ("accuracy", "condition", "communication", "reliability", "delivery")


class Review(IdTimestampMixin, Base):
    __tablename__ = "reviews"
    __table_args__ = (
        UniqueConstraint("order_id", "reviewer_id", name="uq_reviews_order_reviewer"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
        *(
            CheckConstraint(f"{c} IS NULL OR {c} BETWEEN 1 AND 5", name=f"{c}_range")
            for c in _SUBRATINGS
        ),
        CheckConstraint("comment IS NULL OR char_length(comment) <= 1000", name="comment_length"),
        CheckConstraint("reviewer_id <> reviewee_id", name="not_self"),
        enum_check("reviewer_role", ReviewerRole),
        Index("ix_reviews_reviewee_id", "reviewee_id"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    listing_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("listings.id", ondelete="CASCADE"), nullable=False
    )
    reviewer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    reviewee_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    reviewer_role: Mapped[str] = enum_column(
        ReviewerRole, nullable=False, server_default=ReviewerRole.buyer.value
    )
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    accuracy: Mapped[int | None] = mapped_column(SmallInteger)
    condition: Mapped[int | None] = mapped_column(SmallInteger)
    communication: Mapped[int | None] = mapped_column(SmallInteger)
    reliability: Mapped[int | None] = mapped_column(SmallInteger)
    delivery: Mapped[int | None] = mapped_column(SmallInteger)
    comment: Mapped[str | None] = mapped_column(String(1000))


class Favorite(IdTimestampMixin, Base):
    __tablename__ = "favorites"
    __table_args__ = (UniqueConstraint("user_id", "listing_id", name="uq_favorites_user_listing"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    listing_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("listings.id", ondelete="CASCADE"), nullable=False, index=True
    )


class Notification(IdTimestampMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_unread", "user_id", "read_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(48), nullable=False)
    params: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    link: Mapped[str | None] = mapped_column(String(300))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Report(IdTimestampMixin, Base):
    __tablename__ = "reports"
    __table_args__ = (
        enum_check("target_type", ReportTargetType),
        enum_check("status", ReportStatus),
        CheckConstraint("details IS NULL OR char_length(details) <= 2000", name="details_length"),
        Index("ix_reports_status", "status"),
    )

    reporter_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    target_type: Mapped[str] = enum_column(ReportTargetType, nullable=False)
    target_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    reason: Mapped[str] = mapped_column(String(48), nullable=False)
    details: Mapped[str | None] = mapped_column(String(2000))
    status: Mapped[str] = enum_column(
        ReportStatus, nullable=False, server_default=ReportStatus.open.value
    )
    admin_note: Mapped[str | None] = mapped_column(String(1000))


class AiUsage(IdTimestampMixin, Base):
    __tablename__ = "ai_usage"
    __table_args__ = (
        UniqueConstraint("user_id", "day", name="uq_ai_usage_user_day"),
        CheckConstraint("count >= 0", name="count_nonnegative"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    day: Mapped[date] = mapped_column(Date, nullable=False)  # Africa/Mogadishu date (PLAN D7)
    count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
