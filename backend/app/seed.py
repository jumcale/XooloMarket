"""Development seed data (SPEC §9). Idempotent, and refuses to run when ENV=production.

    python -m app.seed

Every row has a deterministic UUID (uuid5), and a row is inserted only if its ID is missing, so
running the seed twice never duplicates data. The whole seed runs in one transaction.

State is written directly here (not through services/, which arrive in Prompt 4), so this module
computes the same invariants the services will enforce: listing stock, commission splits, the
order/offer/delivery status pairs from SPEC §5 and PLAN S8, and the event trail for each.
"""

import asyncio
import os
import shutil
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, TypeVar

from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.lib.ids import business_today, marketplace_id
from app.lib.money import split_commission
from app.models import (
    Base,
    DeliveryEvent,
    DeliveryRequest,
    Favorite,
    Listing,
    ListingPhoto,
    ListingPriceHistory,
    Notification,
    Offer,
    OfferEvent,
    Order,
    OrderEvent,
    ProcurementRequest,
    Report,
    Review,
    SellerContact,
    TransporterProfile,
    User,
    listing_marketplace_seq,
)
from app.models.enums import (
    Currency,
    DeliveryStatus,
    HealthStatus,
    ListingStatus,
    OfferStatus,
    OrderStatus,
    PaymentStatus,
    PriceType,
    ProcurementStatus,
    Purpose,
    Region,
    Role,
    SellerType,
    Sex,
    Species,
)

SEED_NS = uuid.UUID("6f1c2a4e-0b7d-4c55-9a1e-58a3c2d9e001")
# Dev-only login for seeded accounts; override with SEED_PASSWORD. The seed refuses production.
DEFAULT_SEED_PASSWORD = "xoolomarket-dev"  # noqa: S105

M = TypeVar("M", bound=Base)


def sid(key: str) -> uuid.UUID:
    return uuid.uuid5(SEED_NS, key)


def _enum_values(fields: dict[str, Any]) -> dict[str, Any]:
    return {k: (v.value if isinstance(v, (Currency, Region, Sex, Species, ProcurementStatus))
                else v) for k, v in fields.items()}  # fmt: skip


@dataclass
class SeedReport:
    created: dict[str, int] = field(default_factory=dict)
    skipped: dict[str, int] = field(default_factory=dict)
    users_created: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------------------------
# Fixture data
# --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class UserSpec:
    key: str
    email: str
    name: str
    role: Role = Role.user
    lang: str = "so"
    phone: str | None = None
    flags: tuple[bool, bool, bool] = (False, False, False)  # phone, identity, business
    seller_type: SellerType | None = None


USERS = [
    UserSpec("admin", "admin@xoolomarket.test", "XooloMarket Admin", role=Role.admin),
    UserSpec("seller_cali", "cali@xoolomarket.test", "Cali Xasan",
             flags=(True, True, False), seller_type=SellerType.pastoralist),
    UserSpec("seller_hodan", "hodan@xoolomarket.test", "Hodan Maxamed",
             flags=(True, True, True), seller_type=SellerType.trader),
    UserSpec("seller_coop", "coop@xoolomarket.test", "Sanaag Herders Cooperative",
             flags=(True, False, True), seller_type=SellerType.cooperative),
    UserSpec("buyer_faadumo", "faadumo@xoolomarket.test", "Faadumo Cali", phone="252634000101"),
    UserSpec("buyer_yusuf", "yusuf@xoolomarket.test", "Yusuf Axmed", lang="en",
             phone="252634000102"),
    UserSpec("transporter_axmed", "axmed.transport@xoolomarket.test", "Axmed Warsame"),
    UserSpec("transporter_sahra", "sahra.logistics@xoolomarket.test", "Sahra Ismaaciil"),
    UserSpec("exporter_berbera", "export@xoolomarket.test", "Berbera Livestock Export",
             lang="en", flags=(True, True, True)),
]  # fmt: skip
USER_BY_KEY = {u.key: u for u in USERS}
SELLERS = ("seller_cali", "seller_hodan", "seller_coop")

REGION_DISTRICT: dict[Region, str] = {
    Region.awdal: "borama",
    Region.sanaag: "erigavo",
    Region.sool: "las_anod",
    Region.togdheer: "burao",
    Region.maroodi_jeex: "hargeisa",
    Region.saaxil: "berbera",
}


@dataclass(frozen=True)
class SpeciesInfo:
    title: str
    breed: str
    weight: Decimal
    age: Decimal
    usd: Decimal
    purpose: Purpose
    sex: Sex


SPECIES_INFO = {
    Species.camel: SpeciesInfo("Hasha geela", "Siifdaar", Decimal("420.0"), Decimal("5.0"),
                               Decimal("950.00"), Purpose.milk, Sex.female),
    Species.cattle: SpeciesInfo("Lo' hilib", "Boran", Decimal("310.0"), Decimal("3.5"),
                                Decimal("480.00"), Purpose.meat, Sex.mixed),
    Species.sheep: SpeciesInfo("Ido madow", "Berbera Blackhead", Decimal("38.0"), Decimal("1.5"),
                               Decimal("85.10"), Purpose.export, Sex.mixed),
    Species.goat: SpeciesInfo("Ri adhi", "Somali goat", Decimal("32.0"), Decimal("2.0"),
                              Decimal("70.00"), Purpose.sacrifice, Sex.mixed),
}  # fmt: skip

SPECIES_PHOTOS = {sp: tuple(f"{sp.value}-{i}" for i in (1, 2, 3)) for sp in Species}
SLSH_PER_USD = Decimal("8500")  # illustrative, for seed prices only; the app never converts


@dataclass(frozen=True)
class ListingSpec:
    index: int
    key: str
    species: Species
    region: Region
    seller: str
    quantity: int
    currency: Currency
    price_type: PriceType
    status: ListingStatus
    featured: bool
    vet: bool
    inspected: bool
    docs: bool
    delivery: bool

    @property
    def unit_price(self) -> Decimal:
        usd = SPECIES_INFO[self.species].usd
        return (usd * SLSH_PER_USD).quantize(Decimal("1")) if self.currency == "SLSH" else usd


def listing_specs() -> list[ListingSpec]:
    """24 listings: one per species x region, with varied sellers, prices and verification."""
    forced = {5: ListingStatus.draft, 11: ListingStatus.suspended, 17: ListingStatus.expired}
    price_types = (PriceType.fixed, PriceType.negotiable, PriceType.accept_offers)
    specs = []
    for i, (species, region) in enumerate((s, r) for s in Species for r in Region):
        specs.append(
            ListingSpec(
                index=i,
                key=f"listing_{species.value}_{region.value}",
                species=species,
                region=region,
                seller=SELLERS[i % len(SELLERS)],
                quantity=10 if species in (Species.sheep, Species.goat) else 4,
                currency=Currency.SLSH if i % 6 == 4 else Currency.USD,
                price_type=price_types[i % 3],
                status=forced.get(i, ListingStatus.published),
                featured=i in (0, 7, 14, 21),
                vet=i % 3 == 0,
                inspected=i % 4 == 0,
                docs=i % 5 == 0,
                delivery=i % 2 == 0,
            )
        )
    return specs


SELLER_OF_LISTING = {spec.key: spec.seller for spec in listing_specs()}


@dataclass(frozen=True)
class OrderSpec:
    key: str
    listing: str
    buyer: str
    quantity: int
    status: OrderStatus
    delivery: DeliveryStatus | None = None


# Every at-rest order status (PLAN D1) and every delivery status (SPEC §5).
ORDERS = [
    OrderSpec("o_created", "listing_camel_awdal", "buyer_faadumo", 1, OrderStatus.created),
    OrderSpec("o_paid", "listing_cattle_awdal", "buyer_yusuf", 1, OrderStatus.payment_confirmed),
    OrderSpec("o_dr_requested", "listing_sheep_awdal", "buyer_faadumo", 3,
              OrderStatus.transport_requested, DeliveryStatus.requested),
    OrderSpec("o_dr_quoted", "listing_goat_awdal", "buyer_yusuf", 2,
              OrderStatus.transport_requested, DeliveryStatus.quoted),
    OrderSpec("o_dr_accepted", "listing_sheep_sanaag", "buyer_yusuf", 2,
              OrderStatus.transport_requested, DeliveryStatus.accepted),
    OrderSpec("o_dr_scheduled", "listing_goat_sanaag", "buyer_faadumo", 4,
              OrderStatus.transport_requested, DeliveryStatus.pickup_scheduled),
    OrderSpec("o_collected", "listing_cattle_sanaag", "buyer_faadumo", 2,
              OrderStatus.collected, DeliveryStatus.picked_up),
    OrderSpec("o_in_transit", "listing_camel_sanaag", "buyer_yusuf", 4,  # sells out -> reserved
              OrderStatus.in_transit, DeliveryStatus.in_transit),
    OrderSpec("o_delivered", "listing_camel_togdheer", "buyer_faadumo", 2,
              OrderStatus.delivered, DeliveryStatus.delivered),
    OrderSpec("o_received", "listing_cattle_togdheer", "buyer_yusuf", 1,
              OrderStatus.received, DeliveryStatus.confirmed),
    OrderSpec("o_completed_transport", "listing_camel_maroodi_jeex", "buyer_faadumo", 4,
              OrderStatus.completed, DeliveryStatus.confirmed),  # sells out, all done -> sold
    OrderSpec("o_completed", "listing_goat_togdheer", "buyer_yusuf", 5, OrderStatus.completed),
    OrderSpec("o_paid_dr_cancelled", "listing_sheep_togdheer", "buyer_faadumo", 1,
              OrderStatus.payment_confirmed, DeliveryStatus.cancelled),
    OrderSpec("o_cancelled", "listing_cattle_maroodi_jeex", "buyer_yusuf", 1,
              OrderStatus.cancelled),
    OrderSpec("o_disputed", "listing_sheep_maroodi_jeex", "buyer_yusuf", 2, OrderStatus.disputed),
]  # fmt: skip


@dataclass(frozen=True)
class OfferSpec:
    key: str
    listing: str
    buyer: str
    quantity: int
    status: OfferStatus


# Offers that never became orders: every remaining offer status.
OPEN_OFFERS = [
    OfferSpec("of_pending", "listing_camel_sool", "buyer_faadumo", 1, OfferStatus.pending),
    OfferSpec("of_countered", "listing_cattle_sool", "buyer_yusuf", 2, OfferStatus.countered),
    OfferSpec("of_rejected", "listing_sheep_sool", "buyer_faadumo", 3, OfferStatus.rejected),
    OfferSpec("of_withdrawn", "listing_goat_sool", "buyer_yusuf", 2, OfferStatus.withdrawn),
    # On a draft listing: offers expire when a listing leaves `published` (PLAN S4).
    OfferSpec("of_expired", "listing_camel_saaxil", "buyer_yusuf", 1, OfferStatus.expired),
    OfferSpec("of_pending_2", "listing_goat_saaxil", "buyer_yusuf", 4, OfferStatus.pending),
]
OFFER_ACTIONS = {
    OfferStatus.pending: ["create"],
    OfferStatus.countered: ["create", "counter"],
    OfferStatus.rejected: ["create", "reject"],
    OfferStatus.withdrawn: ["create", "withdraw"],
    OfferStatus.expired: ["create", "expire"],
}

_ORDER_HAPPY_PATH = [
    OrderStatus.created,
    OrderStatus.payment_initiated,
    OrderStatus.payment_confirmed,
    OrderStatus.transport_requested,
    OrderStatus.collected,
    OrderStatus.in_transit,
    OrderStatus.delivered,
    OrderStatus.received,
    OrderStatus.completed,
]
_DELIVERY_PATH = [
    DeliveryStatus.requested,
    DeliveryStatus.quoted,
    DeliveryStatus.accepted,
    DeliveryStatus.pickup_scheduled,
    DeliveryStatus.picked_up,
    DeliveryStatus.in_transit,
    DeliveryStatus.delivered,
    DeliveryStatus.confirmed,
]
_BUYER_DELIVERY_STEPS = {
    DeliveryStatus.requested,
    DeliveryStatus.accepted,
    DeliveryStatus.confirmed,
    DeliveryStatus.cancelled,
}
ACTIVE_ORDER_STATUSES = {
    s.value for s in OrderStatus if s not in (OrderStatus.cancelled, OrderStatus.completed)
}


def order_status_path(target: OrderStatus, with_transport: bool) -> list[OrderStatus]:
    if target == OrderStatus.cancelled:
        return [OrderStatus.created, OrderStatus.cancelled]
    if target == OrderStatus.disputed:
        return [*_ORDER_HAPPY_PATH[:3], OrderStatus.disputed]
    path = [s for s in _ORDER_HAPPY_PATH if with_transport or s != OrderStatus.transport_requested]
    return path[: path.index(target) + 1]


def delivery_status_path(target: DeliveryStatus) -> list[DeliveryStatus]:
    if target == DeliveryStatus.cancelled:
        return [DeliveryStatus.requested, DeliveryStatus.quoted, DeliveryStatus.cancelled]
    return _DELIVERY_PATH[: _DELIVERY_PATH.index(target) + 1]


def offer_amount(listing: Listing, quantity: int, discount: Decimal) -> Decimal:
    full: Decimal = listing.price * quantity
    if listing.price_type == PriceType.fixed:
        return full  # SPEC §5: a fixed-price offer must equal price x quantity
    return (full * (Decimal(1) - discount)).quantize(Decimal("0.01"))


def _paid(status: OrderStatus) -> bool:
    return status not in (OrderStatus.created, OrderStatus.cancelled)


def _order_actor(to: OrderStatus, buyer: User, seller: User) -> uuid.UUID | None:
    if to in (OrderStatus.payment_confirmed, OrderStatus.transport_requested):
        return None  # system (SPEC §5)
    if to in (OrderStatus.collected, OrderStatus.in_transit, OrderStatus.delivered):
        return seller.id
    return buyer.id


# --------------------------------------------------------------------------------------------
# Seeder
# --------------------------------------------------------------------------------------------


class Seeder:
    def __init__(self, session: AsyncSession, settings: Settings, password: str) -> None:
        self.s = session
        self.settings = settings
        self.password = password
        self.report = SeedReport()
        self.users: dict[str, User] = {}
        self.listings: dict[str, Listing] = {}
        self.transporters: dict[str, TransporterProfile] = {}

    async def existing(self, model: type[M], key: str) -> M | None:
        row = await self.s.get(model, sid(key))
        if row is not None:
            t = model.__tablename__
            self.report.skipped[t] = self.report.skipped.get(t, 0) + 1
        return row

    async def insert(self, obj: M) -> M:
        self.s.add(obj)
        await self.s.flush()
        t = type(obj).__tablename__
        self.report.created[t] = self.report.created.get(t, 0) + 1
        return obj

    async def add(self, model: type[M], key: str, **fields: Any) -> M:
        """Insert `model(id=sid(key), **fields)` unless that row already exists."""
        row = await self.existing(model, key)
        if row is not None:
            return row
        return await self.insert(model(id=sid(key), **fields))

    async def run(self) -> SeedReport:
        await self.seed_users()
        await self.seed_transporters()
        await self.seed_listings()
        for spec in ORDERS:
            await self.seed_order(spec)
        for offer_spec in OPEN_OFFERS:
            await self.seed_open_offer(offer_spec)
        await self.recompute_stock()
        await self.seed_procurement()
        await self.seed_engagement()
        return self.report

    async def seed_users(self) -> None:
        password_hash: str | None = None
        for u in USERS:
            row = await self.existing(User, f"user:{u.key}")
            if row is None:
                password_hash = password_hash or hash_password(self.password)
                row = await self.insert(
                    User(
                        id=sid(f"user:{u.key}"),
                        email=u.email,
                        password_hash=password_hash,
                        full_name=u.name,
                        role=u.role.value,
                        preferred_lang=u.lang,
                        phone=u.phone,
                        phone_verified=u.flags[0],
                        identity_verified=u.flags[1],
                        business_verified=u.flags[2],
                    )
                )
                self.report.users_created.append(u.email)
            self.users[u.key] = row

    async def seed_transporters(self) -> None:
        profiles = {
            "transporter_axmed": dict(
                business_name="Axmed Xoolo Transport", phone="252634000201", verified=True,
                vehicle_info="Isuzu FVR livestock truck", vehicle_capacity="12 cattle or 60 sheep",
                service_areas=["togdheer", "maroodi_jeex", "saaxil", "awdal"],
                base_rate=Decimal("40.00"), rate_per_km=Decimal("1.20"),
                completed_jobs=2, rating=Decimal("5.00"),  # the two confirmed deliveries below
            ),
            "transporter_sahra": dict(
                business_name="Sahra Logistics", phone="252634000202", verified=False,
                vehicle_info="Mitsubishi Canter", vehicle_capacity="6 cattle or 30 goats",
                service_areas=["sanaag", "sool", "togdheer"],
                base_rate=Decimal("30.00"), rate_per_km=Decimal("1.00"),
                completed_jobs=0, rating=None,
            ),
        }  # fmt: skip
        for key, fields in profiles.items():
            owner = self.users[key]
            self.transporters[key] = await self.add(
                TransporterProfile, f"tp:{key}", user_id=owner.id, owner_name=owner.full_name,
                currency="USD", active=True, **fields,
            )  # fmt: skip

    async def seed_listings(self) -> None:
        self._copy_photos(Path(self.settings.media_root))
        for spec in listing_specs():
            self.listings[spec.key] = await self._listing(spec)
            listing = self.listings[spec.key]
            n = spec.index

            await self.add(
                SellerContact, f"contact:{spec.key}", listing_id=listing.id,
                phone=f"25263{4100000 + n:07d}",
                exact_location=f"Plot {n + 1}, near the water point",
            )  # fmt: skip
            photos = SPECIES_PHOTOS[spec.species]
            for pos in range(1 + n % 2):
                await self.add(
                    ListingPhoto, f"photo:{spec.key}:{pos}", listing_id=listing.id,
                    storage_key=f"seed/{photos[(n + pos) % len(photos)]}", position=pos,
                    width=1200, height=900,
                )  # fmt: skip
            # Some listings show a price drop: an initial entry 10% higher, then today's price.
            dropped = n % 4 == 1
            initial = (listing.price * Decimal("1.10")).quantize(Decimal("0.01"))
            await self.add(
                ListingPriceHistory, f"price:{spec.key}:0", listing_id=listing.id,
                price=initial if dropped else listing.price, note="initial",
            )  # fmt: skip
            if dropped:
                await self.add(
                    ListingPriceHistory, f"price:{spec.key}:1", listing_id=listing.id,
                    price=listing.price, note="price_drop",
                )  # fmt: skip

    async def _listing(self, spec: ListingSpec) -> Listing:
        row = await self.existing(Listing, spec.key)
        if row is not None:
            return row
        # Only draw from the sequence for rows we actually create.
        seq = int(await self.s.scalar(select(listing_marketplace_seq.next_value())) or 0)
        seller = self.users[spec.seller]
        seller_type = USER_BY_KEY[spec.seller].seller_type
        info = SPECIES_INFO[spec.species]
        district = REGION_DISTRICT[spec.region]
        place = district.replace("_", " ").title()
        return await self.insert(
            Listing(
                id=sid(spec.key),
                marketplace_id=marketplace_id(spec.species, seq),
                seller_id=seller.id,
                seller_name_snapshot=seller.full_name,
                seller_type=(seller_type or SellerType.trader).value,
                title=f"{info.title} - {place}",
                species=spec.species.value,
                breed=info.breed,
                sex=info.sex.value,
                age_years=info.age,
                weight_kg=info.weight,
                color="brown" if spec.species in (Species.camel, Species.cattle) else "white",
                health_status=(HealthStatus.vaccinated if spec.vet else HealthStatus.healthy).value,
                purpose=info.purpose.value,
                quantity=spec.quantity,
                quantity_available=spec.quantity,
                description=(
                    "Xoolo caafimaad qaba, si fiican loo daryeelay. "
                    "Healthy, well-kept animals. Details are reported by the seller."
                ),
                price=spec.unit_price,
                currency=spec.currency.value,
                price_type=spec.price_type.value,
                region=spec.region.value,
                district=district,
                public_location=f"{place} livestock market",
                status=spec.status.value,
                veterinarian_verified=spec.vet,
                inspection_completed=spec.inspected,
                documents_uploaded=spec.docs,
                delivery_available=spec.delivery,
                featured=spec.featured,
                views_count=(spec.index * 37) % 250,
            )
        )

    def _copy_photos(self, media: Path) -> None:
        src = Path(__file__).resolve().parent.parent / "seed_assets"
        dest = media / "seed"
        dest.mkdir(parents=True, exist_ok=True)
        for path in sorted(src.glob("*.webp")):
            full, thumb = dest / path.name, dest / f"{path.stem}_thumb.webp"
            if not full.exists():
                shutil.copyfile(path, full)
            if not thumb.exists():
                with Image.open(path) as img:
                    img.thumbnail((400, 400))
                    img.save(thumb, "WEBP", quality=80)

    async def seed_order(self, spec: OrderSpec) -> None:
        listing = self.listings[spec.listing]
        buyer = self.users[spec.buyer]
        seller = self.users[SELLER_OF_LISTING[spec.listing]]
        amount = offer_amount(listing, spec.quantity, Decimal("0.05"))
        commission, payout = split_commission(amount)
        has_transport = spec.delivery is not None
        today = business_today().date()

        offer = await self.add(
            Offer, f"offer:{spec.key}", listing_id=listing.id, buyer_id=buyer.id,
            seller_id=seller.id, amount=amount, quantity=spec.quantity, currency=listing.currency,
            message="Ma iga yeeli kartaa qiimahan?", desired_date=today + timedelta(days=7),
            delivery_required=has_transport, status=OfferStatus.accepted.value,
        )  # fmt: skip
        paid = _paid(spec.status)
        order = await self.add(
            Order, f"order:{spec.key}",
            order_number=f"XM-{today:%Y%m%d}-SEED{ORDERS.index(spec):02d}",
            offer_id=offer.id, listing_id=listing.id, buyer_id=buyer.id, seller_id=seller.id,
            listing_title=listing.title, species=listing.species, quantity=spec.quantity,
            amount=amount, currency=listing.currency, delivery_required=has_transport,
            status=spec.status.value,
            payment_status=(PaymentStatus.simulated_paid if paid else PaymentStatus.pending).value,
            payment_method="demo" if paid else None,
            payment_provider="sandbox" if paid else None,
            commission_amount=commission, seller_payout=payout,
        )  # fmt: skip
        if offer.order_id is None:
            offer.order_id = order.id  # set after insert: offers <-> orders reference each other
            await self.s.flush()

        for i, (action, actor) in enumerate((("create", buyer), ("accept", seller))):
            await self.add(
                OfferEvent, f"offer_event:{spec.key}:{i}", offer_id=offer.id,
                actor_id=actor.id, action=action, amount=amount,
            )  # fmt: skip

        path = order_status_path(spec.status, has_transport)
        for i, (frm, to) in enumerate(zip([None, *path[:-1]], path, strict=True)):
            await self.add(
                OrderEvent, f"order_event:{spec.key}:{i}", order_id=order.id,
                actor_id=_order_actor(to, buyer, seller),
                from_status=frm.value if frm else None, to_status=to.value,
            )  # fmt: skip

        if spec.delivery is not None:
            await self.seed_delivery(spec.key, order, listing, buyer, spec.delivery)

        if spec.status == OrderStatus.completed:
            await self.add(
                Review, f"review:{spec.key}", order_id=order.id, listing_id=listing.id,
                reviewer_id=buyer.id, reviewee_id=seller.id, rating=5, accuracy=5, condition=4,
                communication=5, reliability=5, delivery=5 if has_transport else None,
                comment="Xoolo wanaagsan, iibiye daacad ah. Good animals, honest seller.",
            )  # fmt: skip

    async def seed_delivery(
        self, key: str, order: Order, listing: Listing, buyer: User, target: DeliveryStatus
    ) -> None:
        unassigned = target == DeliveryStatus.requested
        transporter = self.transporters["transporter_axmed"]
        request = await self.add(
            DeliveryRequest, f"delivery:{key}", order_id=order.id,
            transporter_profile_id=None if unassigned else transporter.id,
            pickup_area=listing.public_location or listing.district,
            pickup_region=listing.region, destination="Hargeisa, Jigjiga Yar",
            preferred_date=business_today().date() + timedelta(days=3),
            quote_price=None if unassigned else Decimal("65.00"),
            currency="USD", status=target.value,
        )  # fmt: skip
        transporter_user = self.users["transporter_axmed"]
        path = delivery_status_path(target)
        for i, (frm, to) in enumerate(zip([None, *path[:-1]], path, strict=True)):
            actor = buyer if to in _BUYER_DELIVERY_STEPS else transporter_user
            await self.add(
                DeliveryEvent, f"delivery_event:{key}:{i}", delivery_request_id=request.id,
                actor_id=actor.id, from_status=frm.value if frm else None, to_status=to.value,
            )  # fmt: skip

    async def seed_open_offer(self, spec: OfferSpec) -> None:
        listing = self.listings[spec.listing]
        buyer = self.users[spec.buyer]
        seller = self.users[SELLER_OF_LISTING[spec.listing]]
        amount = offer_amount(listing, spec.quantity, Decimal("0.10"))
        counter = (
            offer_amount(listing, spec.quantity, Decimal("0.03"))
            if spec.status == OfferStatus.countered
            else None
        )
        offer = await self.add(
            Offer, f"offer:{spec.key}", listing_id=listing.id, buyer_id=buyer.id,
            seller_id=seller.id, amount=amount, quantity=spec.quantity, currency=listing.currency,
            message="Waxaan rabaa inaan iibsado.", status=spec.status.value,
            counter_amount=counter,
        )  # fmt: skip
        for i, action in enumerate(OFFER_ACTIONS[spec.status]):
            if action == "expire":
                actor_id = None  # system
            elif action in ("create", "withdraw"):
                actor_id = buyer.id
            else:
                actor_id = seller.id
            await self.add(
                OfferEvent, f"offer_event:{spec.key}:{i}", offer_id=offer.id, actor_id=actor_id,
                action=action, amount=counter if action == "counter" else amount,
            )  # fmt: skip

    async def recompute_stock(self) -> None:
        """Stock = quantity minus units in non-cancelled orders. A sold-out listing is `reserved`,
        or `sold` once none of its orders is still active (PLAN S5). Safe to rerun."""
        rows = await self.s.execute(
            select(Order.listing_id, Order.status, func.sum(Order.quantity))
            .where(Order.status != OrderStatus.cancelled.value)
            .group_by(Order.listing_id, Order.status)
        )
        committed: dict[uuid.UUID, int] = {}
        still_active: dict[uuid.UUID, bool] = {}
        for listing_id, status, qty in rows:
            committed[listing_id] = committed.get(listing_id, 0) + int(qty)
            if status in ACTIVE_ORDER_STATUSES:
                still_active[listing_id] = True
        for listing in self.listings.values():
            listing.quantity_available = listing.quantity - committed.get(listing.id, 0)
            if listing.status not in (ListingStatus.published, ListingStatus.reserved):
                continue
            if listing.quantity_available > 0:
                listing.status = ListingStatus.published.value
            elif still_active.get(listing.id):
                listing.status = ListingStatus.reserved.value
            else:
                listing.status = ListingStatus.sold.value
        await self.s.flush()

    async def seed_procurement(self) -> None:
        owner = self.users["exporter_berbera"]
        requests: list[dict[str, Any]] = [
            dict(species=Species.sheep, quantity=500, sex=Sex.male,
                 age_min_years=Decimal("1.0"), age_max_years=Decimal("2.0"),
                 weight_min_kg=Decimal("30.0"), budget=Decimal("42000.00"),
                 status=ProcurementStatus.open,
                 health_requirements="Vaccinated against PPR; vet certificate required",
                 documentation_requirements="Export health certificate"),
            dict(species=Species.goat, quantity=300, age_min_years=Decimal("1.0"),
                 origin_region=Region.togdheer, status=ProcurementStatus.open,
                 health_requirements="Healthy, no visible disease"),
            dict(species=Species.camel, quantity=40, sex=Sex.male,
                 age_min_years=Decimal("4.0"), age_max_years=Decimal("8.0"),
                 weight_min_kg=Decimal("350.0"), origin_region=Region.sanaag,
                 budget=Decimal("36000.00"), status=ProcurementStatus.matched,
                 documentation_requirements="Ownership letter from the district office"),
        ]  # fmt: skip
        for i, fields in enumerate(requests):
            await self.add(
                ProcurementRequest, f"procurement:{i}", owner_id=owner.id,
                company_name=owner.full_name, contact_name="Maxamuud Jaamac", currency="USD",
                required_date=business_today().date() + timedelta(days=45),
                **_enum_values(fields),
            )  # fmt: skip

    async def _offer_params(self, key: str, listing_key: str) -> dict[str, str]:
        """The same params services/offers.py puts on offer notifications."""
        offer = await self.s.get_one(Offer, sid(f"offer:{key}"))
        return {
            "listing_title": self.listings[listing_key].title,
            "amount": str(offer.counter_amount or offer.amount),
            "currency": offer.currency,
        }

    async def seed_engagement(self) -> None:
        faadumo, yusuf = self.users["buyer_faadumo"], self.users["buyer_yusuf"]
        favorites = [
            (faadumo, "listing_camel_sool"),
            (faadumo, "listing_goat_saaxil"),
            (yusuf, "listing_camel_awdal"),
        ]
        for i, (user, listing_key) in enumerate(favorites):
            await self.add(
                Favorite, f"favorite:{i}", user_id=user.id,
                listing_id=self.listings[listing_key].id,
            )  # fmt: skip
        await self.add(
            Notification, "notification:0", user_id=self.users["seller_cali"].id,
            type="offer_received", link="/offers",
            params=await self._offer_params("of_pending", "listing_camel_sool"),
        )  # fmt: skip
        await self.add(
            Notification, "notification:1", user_id=yusuf.id, type="offer_countered",
            link="/offers", read_at=datetime.now(UTC),
            params=await self._offer_params("of_countered", "listing_cattle_sool"),
        )  # fmt: skip
        await self.add(
            Report, "report:0", reporter_id=faadumo.id, target_type="listing",
            target_id=self.listings["listing_goat_maroodi_jeex"].id, reason="misleading",
            details="The photos don't match the description.",
        )  # fmt: skip


# --------------------------------------------------------------------------------------------
# Entry points
# --------------------------------------------------------------------------------------------


class SeedRefusedError(RuntimeError):
    pass


async def seed(session: AsyncSession, settings: Settings, password: str) -> SeedReport:
    """Seed into `session` without committing (the caller owns the transaction)."""
    if settings.is_production:
        raise SeedRefusedError("Refusing to seed: ENV=production")
    return await Seeder(session, settings, password).run()


async def _main() -> None:
    from app.core.db import dispose_engine, get_sessionmaker

    settings = get_settings()
    password = os.environ.get("SEED_PASSWORD", DEFAULT_SEED_PASSWORD)
    async with get_sessionmaker()() as session:
        report = await seed(session, settings, password)
        await session.commit()
    await dispose_engine()

    print("Seed complete.")  # noqa: T201
    for table, n in sorted(report.created.items()):
        print(f"  created {n:>3} {table}")  # noqa: T201
    if report.users_created:
        print(f"\nDev accounts (password: {password}):")  # noqa: T201
        for email in report.users_created:
            print(f"  {email}")  # noqa: T201
    else:
        print("Nothing new: the seed was already applied.")  # noqa: T201


if __name__ == "__main__":
    try:
        asyncio.run(_main(), loop_factory=asyncio.SelectorEventLoop)
    except SeedRefusedError as exc:
        raise SystemExit(str(exc)) from exc
