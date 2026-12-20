"""Money helpers. Decimal only, never float (CLAUDE.md rule 7)."""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
COMMISSION_RATE = Decimal("0.050")
MAX_AMOUNT = Decimal("1000000000")  # SPEC §5: 0 < amount ≤ 1e9


def round_half_up(value: Decimal) -> Decimal:
    """Round to 2 dp with halves going away from zero (not banker's rounding)."""
    if not isinstance(value, Decimal):
        raise TypeError("money must be Decimal")
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def split_commission(amount: Decimal, rate: Decimal = COMMISSION_RATE) -> tuple[Decimal, Decimal]:
    """Return (commission_amount, seller_payout); they always sum to `amount`."""
    amount = round_half_up(amount)
    commission = round_half_up(amount * rate)
    return commission, amount - commission


def has_at_most_two_decimals(value: Decimal) -> bool:
    exponent = value.as_tuple().exponent
    return isinstance(exponent, int) and exponent >= -2
