"""Admin operations (SPEC §6). Every function requires an admin actor; routers also depend on
require_admin, so this is checked twice on purpose (CLAUDE.md rule 2)."""

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, forbidden, not_found
from app.models import Listing, Order, OrderEvent, Report, TransporterProfile, User
from app.models.enums import ListingStatus, OrderStatus, PaymentStatus, ReportStatus
from app.schemas.admin import (
    AdminListingPatch,
    AdminOverview,
    AdminReportPatch,
    AdminTransporterPatch,
    AdminUserOut,
    AdminUserPatch,
    ResolveDisputeIn,
)
from app.schemas.engagement import ReportOut
from app.schemas.listing import ListingCard
from app.schemas.trade import OrderOut
from app.schemas.transport import TransporterOut
from app.services import permissions as perm
from app.services import trade_views
from app.services.auth import revoke_all_for_user
from app.services.db_helpers import lock
from app.services.listings import (
    _card_query,
    _has_active_orders,
    expire_open_offers,
    to_card,
)
from app.services.notifications import notify
from app.services.orders import _maybe_mark_sold, _return_stock
from app.services.transport import cancel_active_for_order, profile_out

ACTIVE_ORDERS = tuple(
    s.value for s in OrderStatus if s not in (OrderStatus.cancelled, OrderStatus.completed)
)


def _require_admin(actor: User) -> None:
    if not perm.can_use_admin_endpoints(actor):
        raise forbidden("admin_only")


async def overview(db: AsyncSession, actor: User) -> AdminOverview:
    _require_admin(actor)
    money = await db.execute(
        select(Order.currency, func.sum(Order.amount), func.sum(Order.commission_amount))
        .where(Order.status == OrderStatus.completed)
        .group_by(Order.currency)
    )
    gmv: dict[Any, Any] = {}
    commission: dict[Any, Any] = {}
    for currency, amount, fee in money:
        gmv[currency], commission[currency] = amount, fee

    async def by_status(model: Any) -> dict[str, int]:
        rows = await db.execute(select(model.status, func.count()).group_by(model.status))
        return {status: int(n) for status, n in rows}

    return AdminOverview(
        gmv=gmv,
        commission=commission,
        listings_by_status=await by_status(Listing),
        orders_by_status=await by_status(Order),
        open_reports=int(
            await db.scalar(
                select(func.count()).where(
                    Report.status.in_([ReportStatus.open.value, ReportStatus.reviewing.value])
                )
            )
            or 0
        ),
        active_users=int(
            await db.scalar(select(func.count()).where(User.is_active, User.deleted_at.is_(None)))
            or 0
        ),
        transporters_pending_verification=int(
            await db.scalar(
                select(func.count()).where(
                    TransporterProfile.active, TransporterProfile.verified.is_(False)
                )
            )
            or 0
        ),
    )


# --- listings -------------------------------------------------------------------------------------


async def list_listings(
    db: AsyncSession, actor: User, status: str | None, q: str | None, page: int, limit: int
) -> tuple[list[ListingCard], int]:
    _require_admin(actor)
    stmt = _card_query()
    if status:
        stmt = stmt.where(Listing.status == status)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Listing.title.ilike(like), Listing.marketplace_id.ilike(like)))
    total = int(await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = await db.execute(
        stmt.order_by(Listing.created_at.desc()).offset((page - 1) * limit).limit(limit)
    )
    return [to_card(listing, seller, photo) for listing, seller, photo in rows], total


async def patch_listing(
    db: AsyncSession, actor: User, listing_id: uuid.UUID, data: AdminListingPatch
) -> None:
    _require_admin(actor)
    listing = await lock(db, Listing, listing_id)
    if listing is None:
        raise not_found("listing_not_found")
    for flag in ("veterinarian_verified", "inspection_completed", "documents_uploaded", "featured"):
        value = getattr(data, flag)
        if value is not None:
            setattr(listing, flag, value)

    if data.status is not None and data.status != listing.status:
        if listing.status == ListingStatus.reserved and await _has_active_orders(db, listing.id):
            # PLAN S13: keep stock consistent with orders that are still running.
            raise AppError("active_orders", "The listing still has active orders", 409)
        was_published = listing.status == ListingStatus.published
        listing.status = data.status.value
        if was_published and data.status != ListingStatus.published:
            await expire_open_offers(db, listing, reason=f"admin_{data.status.value}")
        if data.status in (ListingStatus.suspended, ListingStatus.rejected):
            notify(
                db,
                listing.seller_id,
                f"listing_{data.status.value}",
                f"/listing/{listing.id}",
                listing_title=listing.title,
            )
    await db.commit()


# --- users ----------------------------------------------------------------------------------------


async def list_users(
    db: AsyncSession, actor: User, q: str | None, page: int, limit: int
) -> tuple[list[AdminUserOut], int]:
    _require_admin(actor)
    stmt = select(User)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.email.ilike(like), User.full_name.ilike(like)))
    total = int(await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = await db.scalars(
        stmt.order_by(User.created_at.desc()).offset((page - 1) * limit).limit(limit)
    )
    return [AdminUserOut.model_validate(u) for u in rows], total


async def patch_user(
    db: AsyncSession, actor: User, user_id: uuid.UUID, data: AdminUserPatch
) -> AdminUserOut:
    _require_admin(actor)
    user = await lock(db, User, user_id)
    if user is None:
        raise not_found("user_not_found")
    if user.id == actor.id and data.is_active is False:
        raise AppError("cannot_deactivate_self", "You can't deactivate your own account", 409)
    for field in data.model_fields_set:
        setattr(user, field, getattr(data, field))
    if data.is_active is False:
        await revoke_all_for_user(db, user.id)  # sign them out everywhere
    await db.commit()
    await db.refresh(user)
    return AdminUserOut.model_validate(user)


# --- reports --------------------------------------------------------------------------------------


async def list_reports(db: AsyncSession, actor: User, status: str | None) -> list[ReportOut]:
    _require_admin(actor)
    stmt = select(Report)
    if status:
        stmt = stmt.where(Report.status == status)
    rows = await db.scalars(stmt.order_by(Report.created_at.desc()).limit(200))
    return [ReportOut.model_validate(r) for r in rows]


async def patch_report(
    db: AsyncSession, actor: User, report_id: uuid.UUID, data: AdminReportPatch
) -> ReportOut:
    _require_admin(actor)
    report = await db.get(Report, report_id)
    if report is None:
        raise not_found("report_not_found")
    report.status = data.status.value
    if "admin_note" in data.model_fields_set:
        report.admin_note = data.admin_note
    await db.commit()
    await db.refresh(report)
    return ReportOut.model_validate(report)


# --- transporters ---------------------------------------------------------------------------------


async def list_transporters(db: AsyncSession, actor: User) -> list[TransporterOut]:
    _require_admin(actor)
    rows = await db.scalars(
        select(TransporterProfile).order_by(
            TransporterProfile.verified, TransporterProfile.created_at.desc()
        )
    )
    return [profile_out(p) for p in rows]


async def patch_transporter(
    db: AsyncSession, actor: User, profile_id: uuid.UUID, data: AdminTransporterPatch
) -> TransporterOut:
    _require_admin(actor)
    profile = await db.get(TransporterProfile, profile_id)
    if profile is None:
        raise not_found("transporter_not_found")
    for field in data.model_fields_set:
        setattr(profile, field, getattr(data, field))
    if data.verified:
        notify(db, profile.user_id, "transporter_verified", "/transport")
    await db.commit()
    await db.refresh(profile)
    return profile_out(profile)


# --- orders and disputes --------------------------------------------------------------------------


async def list_orders(db: AsyncSession, actor: User, status: str | None) -> list[OrderOut]:
    _require_admin(actor)
    stmt = select(Order)
    if status:
        stmt = stmt.where(Order.status == status)
    orders = list(await db.scalars(stmt.order_by(Order.updated_at.desc().nulls_last()).limit(200)))
    return await trade_views._orders_out(db, actor, orders)


async def resolve_dispute(
    db: AsyncSession, actor: User, order_id: uuid.UUID, data: ResolveDisputeIn
) -> None:
    """SPEC §5: disputed -> completed or cancelled, with a note. Cancelling returns the stock,
    marks the demo payment refunded and cancels any active delivery (PLAN S6/S7)."""
    _require_admin(actor)
    order = await db.get(Order, order_id)
    if order is None:
        raise not_found("order_not_found")
    listing = await lock(db, Listing, order.listing_id)
    order = await lock(db, Order, order_id)
    if listing is None or order is None:  # pragma: no cover - FKs
        raise not_found("order_not_found")
    if order.status != OrderStatus.disputed:
        raise AppError(
            "invalid_transition",
            "Only disputed orders can be resolved",
            409,
            {"status": order.status},
        )

    target = OrderStatus(data.outcome)
    db.add(
        OrderEvent(
            order_id=order.id,
            actor_id=actor.id,
            from_status=order.status,
            to_status=target.value,
            note=data.note,
        )
    )
    order.status = target.value
    if target == OrderStatus.cancelled:
        _return_stock(listing, order)
        order.payment_status = PaymentStatus.refunded.value
        await cancel_active_for_order(db, order, actor)
    else:
        await _maybe_mark_sold(db, listing, order.id)
    for party in (order.buyer_id, order.seller_id):
        notify(
            db,
            party,
            f"dispute_resolved_{data.outcome}",
            f"/orders?id={order.id}",
            order_number=order.order_number,
        )
    await db.commit()
