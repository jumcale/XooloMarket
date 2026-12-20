"""Human-facing identifiers (PLAN D7, D11)."""

import secrets
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from app.models.enums import Species

# PLAN D7: calendar dates (order numbers, "today", AI quota day) use Somaliland time.
BUSINESS_TZ = ZoneInfo("Africa/Mogadishu")

# Crockford base32 without I, L, O, U: unambiguous when read aloud or typed on a phone.
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def business_today(now: datetime | None = None) -> datetime:
    return (now or datetime.now(UTC)).astimezone(BUSINESS_TZ)


def marketplace_id(species: Species | str, seq: int) -> str:
    """XLM-CAMEL-000123, from a global Postgres sequence."""
    return f"XLM-{Species(species).value.upper()}-{seq:06d}"


def order_number(now: datetime | None = None) -> str:
    """XM-YYYYMMDD-XXXXXX. Callers retry on a unique violation (collisions are ~1 in 10^9/day)."""
    day = business_today(now).strftime("%Y%m%d")
    suffix = "".join(secrets.choice(_CROCKFORD) for _ in range(6))
    return f"XM-{day}-{suffix}"
