"""Helpers for HTTP-level tests. Rows are created directly in the DB (fast and independent of
the endpoints under test); requests then go through the real API with real tokens."""

import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import httpx

from app.core.db import get_sessionmaker
from app.core.security import create_access_token
from app.lib.money import split_commission
from app.models import Listing, Offer, Order, SellerContact, User


@dataclass
class Member:
    user: User

    @property
    def id(self) -> uuid.UUID:
        return self.user.id

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {create_access_token(self.user.id).token}"}


async def member(role: str = "user", **fields: Any) -> Member:
    n = uuid.uuid4().hex[:10]
    defaults: dict[str, Any] = {
        "email": f"m-{n}@example.test",
        "full_name": f"Member {n}",
        "password_hash": "unused",
        "role": role,
    }
    async with get_sessionmaker()() as db:
        user = User(**(defaults | fields))
        db.add(user)
        await db.commit()
        return Member(user)


async def listing(seller: Member, **fields: Any) -> Listing:
    values: dict[str, Any] = {
        "marketplace_id": f"XLM-GOAT-{uuid.uuid4().int % 10**9:09d}",
        "seller_id": seller.id,
        "seller_name_snapshot": seller.user.full_name,
        "seller_type": "trader",
        "title": "Ri adhi Burco",
        "species": "goat",
        "breed": "Somali goat",
        "sex": "mixed",
        "purpose": "meat",
        "quantity": 5,
        "quantity_available": 5,
        "price": Decimal("70.00"),
        "currency": "USD",
        "price_type": "negotiable",
        "region": "togdheer",
        "district": "burao",
        "status": "published",
        "description": "Ri caafimaad qaba",
    }
    async with get_sessionmaker()() as db:
        row = Listing(**(values | fields))
        db.add(row)
        await db.flush()
        db.add(SellerContact(listing_id=row.id, phone="252634112233", exact_location="Plot 7"))
        await db.commit()
        return row


async def offer(item: Listing, buyer: Member, **fields: Any) -> Offer:
    values: dict[str, Any] = {
        "listing_id": item.id,
        "buyer_id": buyer.id,
        "seller_id": item.seller_id,
        "amount": Decimal("130.00"),
        "quantity": 2,
        "currency": item.currency,
        "status": "pending",
    }
    async with get_sessionmaker()() as db:
        row = Offer(**(values | fields))
        db.add(row)
        await db.commit()
        return row


async def order(item: Listing, buyer: Member, status: str = "created", qty: int = 1) -> Order:
    """An accepted offer plus its order, with stock taken from the listing."""
    accepted = await offer(item, buyer, status="accepted", quantity=qty,
                           amount=item.price * qty)  # fmt: skip
    commission, payout = split_commission(accepted.amount)
    async with get_sessionmaker()() as db:
        row = Order(
            order_number=f"XM-20261220-{uuid.uuid4().hex[:6].upper()}",
            offer_id=accepted.id, listing_id=item.id, buyer_id=buyer.id,
            seller_id=item.seller_id, listing_title=item.title, species=item.species,
            quantity=qty, amount=accepted.amount, currency=item.currency, status=status,
            payment_status="pending" if status in ("created", "cancelled") else "simulated_paid",
            commission_amount=commission, seller_payout=payout,
        )  # fmt: skip
        db.add(row)
        stock = await db.get(Listing, item.id)
        assert stock is not None
        if status != "cancelled":
            stock.quantity_available -= qty
        await db.commit()
        return row


async def set_fields(model: type, row_id: uuid.UUID, **fields: Any) -> None:
    async with get_sessionmaker()() as db:
        row = await db.get(model, row_id)
        assert row is not None
        for key, value in fields.items():
            setattr(row, key, value)
        await db.commit()


async def fetch(model: type, row_id: uuid.UUID) -> Any:
    async with get_sessionmaker()() as db:
        return await db.get(model, row_id)


def code(resp: httpx.Response) -> str:
    return str(resp.json().get("code"))


async def transporter(
    verified: bool = True, areas: tuple[str, ...] = ("togdheer",), **fields: Any
) -> tuple[Member, Any]:
    """A member with an active transporter profile."""
    from app.models import TransporterProfile

    person = await member()
    async with get_sessionmaker()() as db:
        profile = TransporterProfile(
            user_id=person.id, business_name="Gaadiid Xoolo", owner_name=person.user.full_name,
            phone="252634555666", service_areas=list(areas), verified=verified, active=True,
            **fields,
        )  # fmt: skip
        db.add(profile)
        await db.commit()
        return person, profile


async def delivery(
    order_row: Order, profile: Any | None, status: str = "requested", **fields: Any
) -> Any:
    from app.models import DeliveryRequest

    async with get_sessionmaker()() as db:
        row = DeliveryRequest(
            order_id=order_row.id, transporter_profile_id=profile.id if profile else None,
            pickup_area="Burao market", pickup_region="togdheer", destination="Hargeisa",
            currency=order_row.currency, status=status,
            quote_price=None if status == "requested" else Decimal("65.00"), **fields,
        )  # fmt: skip
        db.add(row)
        await db.commit()
        return row
