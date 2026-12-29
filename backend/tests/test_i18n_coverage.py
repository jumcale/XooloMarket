"""Every error code and notification type the API can send has a Somali and an English text.

Codes are read from the source with `ast`, so adding one without translating it fails here
(CLAUDE.md rule 9).
"""

import ast
import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from app.core.errors import _HTTP_CODES
from app.lib.regions import DISTRICTS
from app.models import enums
from app.services import orders, transport

ROOT = Path(__file__).resolve().parents[2]
I18N = ROOT / "frontend" / "src" / "i18n"
APP = ROOT / "backend" / "app"

# Functions whose string argument at this position is an error code.
CODE_ARGUMENT = {
    "AppError": 0,
    "not_found": 0,
    "forbidden": 0,
    "not_authenticated": 0,
    "error_body": 0,
    "ensure_allowed": 1,
}
# Built with f-strings in the services, so listed here by hand.
DYNAMIC_NOTIFICATIONS = {
    "offer_rejected",
    "offer_withdrawn",
    "listing_suspended",
    "listing_rejected",
    "dispute_resolved_completed",
    "dispute_resolved_cancelled",
}


def _calls() -> Iterator[tuple[str, ast.Call]]:
    for path in APP.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                func = node.func
                name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
                yield name, node


def _strings(call: ast.Call, position: int) -> Iterator[str]:
    if len(call.args) > position:
        for node in ast.walk(call.args[position]):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                yield node.value


def error_codes() -> set[str]:
    codes = {
        code
        for name, call in _calls()
        if name in CODE_ARGUMENT
        for code in _strings(call, CODE_ARGUMENT[name])
    }
    return codes | set(_HTTP_CODES.values()) | {"http_error", "not_found", "forbidden"}


def notification_types() -> set[str]:
    literal = {
        call.args[2].value
        for name, call in _calls()
        if name == "notify" and len(call.args) > 2 and isinstance(call.args[2], ast.Constant)
    }
    return (
        {str(t) for t in literal}
        | set(orders.NOTIFY.values())
        | set(transport.NOTIFY_TYPE.values())
        | DYNAMIC_NOTIFICATIONS
    )


def test_the_scan_finds_codes() -> None:
    """Guards against the scan silently matching nothing."""
    assert {"duplicate_offer", "contact_locked", "own_listing", "not_order_buyer"} <= error_codes()
    assert {"offer_received", "order_paid", "delivery_quoted"} <= notification_types()


@pytest.mark.parametrize("lang", ["so", "en"])
def test_every_code_and_notification_is_translated(lang: str) -> None:
    texts = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
    wanted = {f"error.{c}" for c in error_codes()} | {f"notify.{n}" for n in notification_types()}
    assert sorted(k for k in wanted if not texts.get(k)) == []


# Dictionary prefix for each enum the UI shows.
ENUM_PREFIX = {
    "species": enums.Species,
    "sex": enums.Sex,
    "health": enums.HealthStatus,
    "purpose": enums.Purpose,
    "sellerType": enums.SellerType,
    "priceType": enums.PriceType,
    "region": enums.Region,
    "listingStatus": enums.ListingStatus,
    "offerStatus": enums.OfferStatus,
    "orderStatus": enums.OrderStatus,
    "deliveryStatus": enums.DeliveryStatus,
    "procurementStatus": enums.ProcurementStatus,
    "reportStatus": enums.ReportStatus,
}


@pytest.mark.parametrize("lang", ["so", "en"])
def test_every_enum_value_and_district_is_translated(lang: str) -> None:
    texts = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
    wanted = {f"{prefix}.{value}" for prefix, enum in ENUM_PREFIX.items() for value in enum}
    wanted |= {f"district.{name}" for names in DISTRICTS.values() for name in names}
    assert sorted(k for k in wanted if not texts.get(k)) == []


def test_frontend_districts_match_the_server() -> None:
    districts = ROOT / "frontend" / "src" / "lib" / "districts.json"
    assert json.loads(districts.read_text(encoding="utf-8")) == {
        region.value: list(names) for region, names in DISTRICTS.items()
    }
