"""Audit (Prompt 8): no endpoint returns seller_contacts data outside the unlock rule (SPEC §4).

Two independent nets, both of which fail when somebody adds an endpoint and forgets this rule:
1. by schema: only known response models may have a phone or exact-location field;
2. by behavior: every GET endpoint, as every role, in every order and delivery state, is searched
   for the seller's phone and exact location.
"""

import re
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.models import SellerContact
from app.models.enums import DeliveryStatus
from tests import api_helpers as h
from tests.test_delivery_machine import ORDER_FOR

pytestmark = pytest.mark.usefixtures("clean_db")

PRIVATE_FIELD = re.compile(r"phone$|exact_location|whatsapp")
# Response model -> why it may carry such a field.
ALLOWED_MODELS = {
    "ContactOut": "GET /listings/{id}/contact, behind the unlock rule",
    "PickupContact": "the assigned transporter, accepted through in transit (PLAN Q3, D3)",
    "MeOut": "the signed-in user's own phone",
    "TransporterOut": "a transporter's business phone, public by their choice",
}
SELLER_PHONE = "252634112233"  # tests/api_helpers.py
EXACT_LOCATION = "Plot 7"
WINDOW = {"accepted", "pickup_scheduled", "picked_up", "in_transit"}


def _refs(node: Any) -> set[str]:
    if isinstance(node, dict):
        found = {node["$ref"].rsplit("/", 1)[-1]} if "$ref" in node else set()
        return found.union(*(_refs(v) for v in node.values()))
    if isinstance(node, list):
        return set().union(*(_refs(v) for v in node))
    return set()


async def test_only_known_response_models_have_private_fields(app: FastAPI) -> None:
    spec = app.openapi()
    schemas = spec["components"]["schemas"]
    todo = set()
    for methods in spec["paths"].values():
        for operation in methods.values():
            todo |= _refs(operation["responses"])
    returned: set[str] = set()
    while todo:
        name = todo.pop()
        if name not in returned:
            returned.add(name)
            todo |= _refs(schemas[name])
    private = {
        name
        for name in returned
        if any(PRIVATE_FIELD.search(field) for field in schemas[name].get("properties", {}))
    }
    assert private == set(ALLOWED_MODELS)


async def test_contact_table_has_no_other_columns() -> None:
    """A new column in seller_contacts needs a decision here before it can be returned."""
    columns = {c.name for c in SellerContact.__table__.columns}
    assert columns == {"id", "listing_id", "phone", "exact_location", "created_at", "updated_at"}


@pytest.mark.parametrize("status", ["none", *[s.value for s in DeliveryStatus]])
async def test_every_get_endpoint_as_every_role(
    app: FastAPI, client: httpx.AsyncClient, status: str
) -> None:
    seller, buyer = await h.member(), await h.member()
    driver, profile = await h.transporter()
    _, other_profile = await h.transporter()
    item = await h.listing(seller)
    paid = status != "none"
    order = await h.order(item, buyer, status=ORDER_FOR[status] if paid else "created")
    delivery = await h.delivery(order, profile, status) if paid else None
    people = {
        "guest": {},
        "seller": seller.headers,
        "buyer": buyer.headers,
        "transporter": driver.headers,
        "outsider": (await h.member()).headers,
        "admin": (await h.member("admin")).headers,
    }
    ids = {
        "listing_id": item.id,
        "order_id": order.id,
        "offer_id": order.offer_id,
        "user_id": seller.id,
        "request_id": delivery.id if delivery else order.id,
        "profile_id": other_profile.id,
    }
    contact_path = "/api/v1/listings/{listing_id}/contact"
    transporter_paths = {
        "/api/v1/me/delivery-requests",
        "/api/v1/delivery-requests/{request_id}",
    }
    leaks: set[tuple[str, str]] = set()
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if "get" not in methods:
            continue
        url = path.format(**ids)  # KeyError here: a new path parameter needs an id above
        query = "?as=transporter" if path == "/api/v1/me/delivery-requests" else ""
        for role, headers in people.items():
            for target in {url, url + query}:
                resp = await client.get(target, headers=headers)
                assert resp.status_code < 500, (target, role)
                checked += 1
                if SELLER_PHONE in resp.text or EXACT_LOCATION in resp.text:
                    leaks.add((role, path))

    expected = {("seller", contact_path), ("admin", contact_path)}
    if paid and ORDER_FOR[status] != "cancelled":
        expected.add(("buyer", contact_path))
    if status in WINDOW:
        expected.add(("transporter", contact_path))
        expected |= {("transporter", p) for p in transporter_paths}
    assert leaks == expected
    assert checked > 100
