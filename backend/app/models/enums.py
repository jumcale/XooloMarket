"""Domain enums (SPEC §2, §5). Stored as VARCHAR with CHECK constraints, not native PG enums,
so adding a value later is a one-line migration instead of an ALTER TYPE."""

from enum import StrEnum


class Role(StrEnum):
    user = "user"
    admin = "admin"


class Lang(StrEnum):
    so = "so"
    en = "en"


class SellerType(StrEnum):
    pastoralist = "pastoralist"
    farmer = "farmer"
    trader = "trader"
    exporter = "exporter"
    cooperative = "cooperative"


class Species(StrEnum):
    camel = "camel"
    cattle = "cattle"
    sheep = "sheep"
    goat = "goat"


class Sex(StrEnum):
    male = "male"
    female = "female"
    mixed = "mixed"


class HealthStatus(StrEnum):
    healthy = "healthy"
    vaccinated = "vaccinated"
    needs_attention = "needs_attention"
    unknown = "unknown"


class Purpose(StrEnum):
    meat = "meat"
    milk = "milk"
    breeding = "breeding"
    sacrifice = "sacrifice"
    export = "export"
    mixed = "mixed"


class Currency(StrEnum):
    USD = "USD"
    SLSH = "SLSH"


class PriceType(StrEnum):
    fixed = "fixed"
    negotiable = "negotiable"
    accept_offers = "accept_offers"


class Region(StrEnum):
    awdal = "awdal"
    sanaag = "sanaag"
    sool = "sool"
    togdheer = "togdheer"
    maroodi_jeex = "maroodi_jeex"
    saaxil = "saaxil"


class ListingStatus(StrEnum):
    draft = "draft"
    pending_review = "pending_review"
    published = "published"
    reserved = "reserved"
    sold = "sold"
    expired = "expired"
    suspended = "suspended"
    rejected = "rejected"


class OfferStatus(StrEnum):
    pending = "pending"
    countered = "countered"
    accepted = "accepted"
    rejected = "rejected"
    withdrawn = "withdrawn"
    expired = "expired"


OPEN_OFFER_STATUSES = (OfferStatus.pending, OfferStatus.countered)


class OrderStatus(StrEnum):
    # PLAN D1: the full set. payment_initiated appears in events; pay_demo never leaves it at rest.
    created = "created"
    payment_initiated = "payment_initiated"
    payment_confirmed = "payment_confirmed"
    transport_requested = "transport_requested"
    collected = "collected"
    in_transit = "in_transit"
    delivered = "delivered"
    received = "received"
    completed = "completed"
    cancelled = "cancelled"
    disputed = "disputed"


class PaymentStatus(StrEnum):
    pending = "pending"
    simulated_paid = "simulated_paid"
    confirmed = "confirmed"
    failed = "failed"
    refunded = "refunded"


class DeliveryStatus(StrEnum):
    requested = "requested"
    quoted = "quoted"
    accepted = "accepted"
    pickup_scheduled = "pickup_scheduled"
    picked_up = "picked_up"
    in_transit = "in_transit"
    delivered = "delivered"
    confirmed = "confirmed"
    cancelled = "cancelled"


class ProcurementStatus(StrEnum):
    open = "open"
    matched = "matched"
    in_progress = "in_progress"
    fulfilled = "fulfilled"
    closed = "closed"


class ReportTargetType(StrEnum):
    listing = "listing"
    user = "user"


class ReportStatus(StrEnum):
    open = "open"
    reviewing = "reviewing"
    resolved = "resolved"
    dismissed = "dismissed"


class ReviewerRole(StrEnum):
    buyer = "buyer"
