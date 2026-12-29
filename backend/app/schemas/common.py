from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from app.lib.money import MAX_AMOUNT, has_at_most_two_decimals
from app.lib.phone import phone_digits


class Page[T](BaseModel):
    items: list[T]
    page: int
    limit: int
    total: int


def _money(value: Decimal) -> Decimal:
    if not value.is_finite() or value <= 0 or value > MAX_AMOUNT:
        raise ValueError("amount must be greater than 0 and at most 1,000,000,000")
    if not has_at_most_two_decimals(value):
        raise ValueError("amount may have at most 2 decimal places")
    return value


# Request money: Decimal (JSON numbers or strings), never float (CLAUDE.md rule 7).
Money = Annotated[Decimal, AfterValidator(_money)]


def _phone(value: str) -> str:
    digits = phone_digits(value)
    if digits is None:
        raise ValueError("phone must be a mobile number like 0634112233, or have a country code")
    return digits


# Stored as E.164 digits without "+" (SPEC §2).
Phone = Annotated[str, Field(max_length=32), AfterValidator(_phone)]


class UserRef(BaseModel):
    id: str
    full_name: str


def reject_nulls(model: BaseModel, nullable: set[str]) -> None:
    """PATCH bodies: a missing field is kept, and null clears only what the column allows."""
    for name in model.model_fields_set - nullable:
        if getattr(model, name) is None:
            raise ValueError(f"{name} can't be null")
