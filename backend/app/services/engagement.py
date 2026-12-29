"""Procurement (with matching), public reviews, the notifications inbox and user reports."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import Select, and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, not_found
from app.models import Listing, Notification, Order, ProcurementRequest, Report, Review, User
from app.models.enums import ListingStatus, ProcurementStatus, ReportTargetType, Sex
from app.schemas.engagement import (
    NotificationOut,
    NotificationsOut,
    NotificationsReadIn,
    ProcurementCreate,
    ProcurementMatch,
    ProcurementOut,
    ProcurementUpdate,
    ReportCreate,
    ReportOut,
    ReviewOut,
    ReviewSummary,
)
from app.services import permissions as perm
from app.services.listings import _card_query, to_card

PUBLIC_PROCUREMENT = (
    ProcurementStatus.open,
    ProcurementStatus.matched,
    ProcurementStatus.in_progress,
)


# --- procurement --------------------------------------------------------------------------------


def _procurement_out(row: ProcurementRequest, actor: User | None) -> ProcurementOut:
    out = ProcurementOut.model_validate(row)
    out.is_owner = actor is not None and actor.id == row.owner_id
    return out


async def list_procurement(
    db: AsyncSession, actor: User | None, species: str | None, mine: bool
) -> list[ProcurementOut]:
    stmt = select(ProcurementRequest)
    if mine and actor is not None:
        stmt = stmt.where(ProcurementRequest.owner_id == actor.id)
    else:  # guests browse open requests (CLAUDE.md rule 4)
        stmt = stmt.where(ProcurementRequest.status.in_([s.value for s in PUBLIC_PROCUREMENT]))
    if species:
        stmt = stmt.where(ProcurementRequest.species == species)
    rows = await db.scalars(stmt.order_by(ProcurementRequest.created_at.desc()).limit(100))
    return [_procurement_out(r, actor) for r in rows]


async def _visible_procurement(
    db: AsyncSession, actor: User | None, request_id: uuid.UUID
) -> ProcurementRequest:
    row = await db.get(ProcurementRequest, request_id)
    visible = row is not None and (
        row.status in PUBLIC_PROCUREMENT
        or (actor is not None and actor.id == row.owner_id)
        or perm.is_admin(actor)
    )
    if row is None or not visible:
        raise not_found("procurement_not_found")
    return row


async def get_procurement(
    db: AsyncSession, actor: User | None, request_id: uuid.UUID
) -> ProcurementOut:
    return _procurement_out(await _visible_procurement(db, actor, request_id), actor)


async def create_procurement(
    db: AsyncSession, actor: User, data: ProcurementCreate
) -> ProcurementOut:
    row = ProcurementRequest(
        owner_id=actor.id,  # never from the request (rule 1)
        status=ProcurementStatus.open.value,
        **data.model_dump(mode="json")
        | {
            k: getattr(data, k)
            for k in (
                "age_min_years",
                "age_max_years",
                "weight_min_kg",
                "weight_max_kg",
                "budget",
                "required_date",
            )
        },
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _procurement_out(row, actor)


async def update_procurement(
    db: AsyncSession, actor: User, request_id: uuid.UUID, data: ProcurementUpdate
) -> ProcurementOut:
    row = await _visible_procurement(db, actor, request_id)
    perm.ensure_allowed(row.owner_id == actor.id or perm.is_admin(actor), "not_owner")
    for field in data.model_fields_set:
        value = getattr(data, field)
        setattr(row, field, value.value if hasattr(value, "value") else value)
    lo, hi = row.age_min_years, row.age_max_years
    wlo, whi = row.weight_min_kg, row.weight_max_kg
    if (lo is not None and hi is not None and lo > hi) or (
        wlo is not None and whi is not None and wlo > whi
    ):
        raise AppError("invalid_range", "Minimum must not exceed maximum", 422)
    await db.commit()
    await db.refresh(row)
    return _procurement_out(row, actor)


def _match_query(req: ProcurementRequest) -> Select:  # type: ignore[type-arg]
    stmt = _card_query().where(
        Listing.status == ListingStatus.published,
        Listing.species == req.species,
        Listing.quantity_available >= 1,  # partial supply counts (PLAN A8)
        Listing.seller_id != req.owner_id,
    )
    if req.origin_region:
        stmt = stmt.where(Listing.region == req.origin_region)
    if req.sex and req.sex != Sex.mixed:
        stmt = stmt.where(Listing.sex.in_([req.sex, Sex.mixed.value]))
    # Unknown ages/weights on a listing don't exclude it: the buyer can ask.
    if req.age_min_years is not None:
        stmt = stmt.where((Listing.age_years.is_(None)) | (Listing.age_years >= req.age_min_years))
    if req.age_max_years is not None:
        stmt = stmt.where((Listing.age_years.is_(None)) | (Listing.age_years <= req.age_max_years))
    if req.weight_min_kg is not None:
        stmt = stmt.where((Listing.weight_kg.is_(None)) | (Listing.weight_kg >= req.weight_min_kg))
    if req.weight_max_kg is not None:
        stmt = stmt.where((Listing.weight_kg.is_(None)) | (Listing.weight_kg <= req.weight_max_kg))
    return stmt.order_by(Listing.quantity_available.desc(), Listing.created_at.desc()).limit(50)


async def matches(
    db: AsyncSession, actor: User | None, request_id: uuid.UUID
) -> list[ProcurementMatch]:
    req = await _visible_procurement(db, actor, request_id)
    rows = await db.execute(_match_query(req))
    out = []
    for listing, seller, photo in rows:
        coverage = min(Decimal(1), Decimal(listing.quantity_available) / Decimal(req.quantity))
        out.append(
            ProcurementMatch(
                listing=to_card(listing, seller, photo), coverage=coverage.quantize(Decimal("0.01"))
            )
        )
    return out


# --- reviews ------------------------------------------------------------------------------------

SUBRATINGS = ("accuracy", "condition", "communication", "reliability", "delivery")


async def user_reviews(db: AsyncSession, user_id: uuid.UUID) -> ReviewSummary:
    user = await db.get(User, user_id)
    if user is None:
        raise not_found("user_not_found")
    agg = (
        await db.execute(
            select(
                func.round(func.avg(Review.rating), 2),
                func.count(Review.id),
                *(func.round(func.avg(getattr(Review, c)), 2) for c in SUBRATINGS),
            ).where(Review.reviewee_id == user_id)
        )
    ).one()
    reviewer = User.__table__.alias("reviewer")
    recent = await db.execute(
        select(Review, reviewer.c.full_name, Order.listing_title)
        .join(reviewer, reviewer.c.id == Review.reviewer_id)
        .join(Order, Order.id == Review.order_id)
        .where(Review.reviewee_id == user_id)
        .order_by(Review.created_at.desc())
        .limit(20)
    )
    return ReviewSummary(
        user_id=user_id,
        rating_avg=agg[0],
        rating_count=int(agg[1]),
        subratings=dict(zip(SUBRATINGS, agg[2:], strict=True)),
        recent=[
            ReviewOut(
                id=r.id,
                rating=r.rating,
                accuracy=r.accuracy,
                condition=r.condition,
                communication=r.communication,
                reliability=r.reliability,
                delivery=r.delivery,
                comment=r.comment,
                reviewer_name=_first_name(name),
                listing_title=title,
                created_at=r.created_at,
            )
            for r, name, title in recent
        ],
    )


def _first_name(full_name: str) -> str:
    """Public reviews show the reviewer's first name only."""
    return full_name.split()[0] if full_name.strip() else "-"


# --- notifications ------------------------------------------------------------------------------


async def my_notifications(
    db: AsyncSession, actor: User, unread_only: bool, limit: int
) -> NotificationsOut:
    stmt = select(Notification).where(Notification.user_id == actor.id)
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    rows = await db.scalars(stmt.order_by(Notification.created_at.desc()).limit(limit))
    unread = await db.scalar(
        select(func.count()).where(Notification.user_id == actor.id, Notification.read_at.is_(None))
    )
    return NotificationsOut(
        items=[NotificationOut.model_validate(n) for n in rows], unread_count=int(unread or 0)
    )


async def mark_read(db: AsyncSession, actor: User, data: NotificationsReadIn) -> int:
    """Own notifications only (SPEC §4): other users' IDs simply match nothing."""
    condition = and_(Notification.user_id == actor.id, Notification.read_at.is_(None))
    if not data.all:
        condition = and_(condition, Notification.id.in_(data.ids or []))
    result = await db.execute(
        update(Notification).where(condition).values(read_at=datetime.now(UTC))
    )
    await db.commit()
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


# --- reports ------------------------------------------------------------------------------------


async def create_report(db: AsyncSession, actor: User, data: ReportCreate) -> ReportOut:
    if data.target_type == ReportTargetType.listing:
        listing = await db.get(Listing, data.target_id)
        if listing is None or not perm.can_read_listing(actor, listing):
            raise not_found("listing_not_found")
    else:
        target = await db.get(User, data.target_id)
        if target is None or target.id == actor.id:
            raise not_found("user_not_found")
    report = Report(
        reporter_id=actor.id,
        target_type=data.target_type.value,
        target_id=data.target_id,
        reason=data.reason,
        details=data.details,
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return ReportOut.model_validate(report)


async def my_reports(db: AsyncSession, actor: User) -> list[ReportOut]:
    rows = await db.scalars(
        select(Report).where(Report.reporter_id == actor.id).order_by(Report.created_at.desc())
    )
    return [ReportOut.model_validate(r) for r in rows]
