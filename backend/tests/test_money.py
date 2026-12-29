import re
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.lib.ids import marketplace_id, order_number
from app.lib.money import has_at_most_two_decimals, round_half_up, split_commission
from app.lib.regions import DISTRICTS, is_valid_district
from app.models.enums import Region


@pytest.mark.parametrize(
    ("amount", "commission", "payout"),
    [
        ("85.10", "4.26", "80.84"),  # 4.255 rounds half up, not to even
        ("0.01", "0.00", "0.01"),  # 0.0005 rounds down
        ("0.10", "0.01", "0.09"),  # 0.005 rounds up
        ("0.30", "0.02", "0.28"),  # 0.015 rounds up (banker's would give 0.02 too)
        ("0.50", "0.03", "0.47"),  # 0.025: banker's would give 0.02
        ("1000000000.00", "50000000.00", "950000000.00"),
        ("140.00", "7.00", "133.00"),
    ],
)
def test_commission_split(amount: str, commission: str, payout: str) -> None:
    c, p = split_commission(Decimal(amount))
    assert (c, p) == (Decimal(commission), Decimal(payout))
    assert c + p == Decimal(amount)


def test_round_half_up_rejects_float() -> None:
    with pytest.raises(TypeError):
        round_half_up(0.1)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("value", "ok"), [("10", True), ("10.5", True), ("10.55", True), ("10.555", False)]
)
def test_at_most_two_decimals(value: str, ok: bool) -> None:
    assert has_at_most_two_decimals(Decimal(value)) is ok


def test_marketplace_id_format() -> None:
    assert marketplace_id("camel", 123) == "XLM-CAMEL-000123"


def test_order_number_uses_somaliland_date() -> None:
    # 22:30 UTC on 19 Dec is 01:30 on 20 Dec in Africa/Mogadishu (UTC+3).
    number = order_number(datetime(2026, 12, 19, 22, 30, tzinfo=UTC))
    assert re.fullmatch(r"XM-20261220-[0-9A-HJKMNP-TV-Z]{6}", number)


def test_every_region_has_districts() -> None:
    assert set(DISTRICTS) == set(Region)
    assert is_valid_district("togdheer", "burao")
    assert not is_valid_district("togdheer", "hargeisa")
    assert not is_valid_district("nowhere", "burao")
