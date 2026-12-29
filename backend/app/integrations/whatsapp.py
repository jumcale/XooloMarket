"""Meta WhatsApp Cloud API client (SPEC §7). Optional: a no-op when not configured.

Known platform limit: free-form text only reaches people inside Meta's 24-hour customer-service
window; business-initiated messages need pre-approved templates. `send_template` is stubbed behind
the same interface until templates are approved. Check the current Graph API version in Meta's docs
and set WHATSAPP_GRAPH_VERSION. Nothing here has been verified against the live API.

Never logs phone numbers or message bodies (CLAUDE.md rule 10).
"""

import logging
import re
from dataclasses import dataclass

import httpx

from app.core.config import get_settings

logger = logging.getLogger("app.whatsapp")

MAX_BODY_CHARS = 1000
TIMEOUT_SECONDS = 10.0


@dataclass(frozen=True)
class SendResult:
    sent: bool
    reason: str | None = None


def normalize_phone(raw: str | None) -> str | None:
    """Digits only, without a leading 00; at least 8 digits, else None."""
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("00"):
        digits = digits[2:]
    return digits if 8 <= len(digits) <= 15 else None


def _config() -> tuple[str, str, str] | None:
    s = get_settings()
    if not (s.whatsapp_access_token and s.whatsapp_phone_number_id and s.whatsapp_graph_version):
        return None
    return (
        s.whatsapp_access_token.get_secret_value(),
        s.whatsapp_phone_number_id,
        s.whatsapp_graph_version,
    )


def is_configured() -> bool:
    return _config() is not None


async def send_text(
    to: str | None, body: str, *, transport: httpx.AsyncBaseTransport | None = None
) -> SendResult:
    """Send a text message. Never raises: failures come back as SendResult(sent=False)."""
    config = _config()
    if config is None:
        return SendResult(False, "whatsapp_not_configured")
    number = normalize_phone(to)
    if number is None:
        logger.info("whatsapp_skipped", extra={"reason": "invalid_phone"})
        return SendResult(False, "invalid_phone")
    token, phone_number_id, version = config
    payload = {
        "messaging_product": "whatsapp",
        "to": number,
        "type": "text",
        "text": {"preview_url": False, "body": body[:MAX_BODY_CHARS]},
    }
    url = f"https://graph.facebook.com/{version}/{phone_number_id}/messages"
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=transport) as client:
            resp = await client.post(
                url, json=payload, headers={"Authorization": f"Bearer {token}"}
            )
    except httpx.HTTPError as exc:
        logger.warning("whatsapp_failed", extra={"reason": "network", "error": type(exc).__name__})
        return SendResult(False, "network_error")
    if resp.status_code >= 400:
        logger.warning("whatsapp_failed", extra={"reason": "http", "status": resp.status_code})
        return SendResult(False, f"http_{resp.status_code}")
    return SendResult(True)


async def send_template(to: str | None, template: str, params: list[str]) -> SendResult:
    """Placeholder until message templates are approved in Meta Business Manager."""
    return SendResult(False, "templates_not_implemented")


# --- Bilingual message bodies (Somali first, SPEC §7) ------------------------------------------

_MESSAGES: dict[str, tuple[str, str]] = {
    "offer_received": (
        "XooloMarket: Dalab cusub ayaa laga sameeyay '{title}': {amount} {currency}.",
        "XooloMarket: New offer on '{title}': {amount} {currency}.",
    ),
    "counter_accepted": (
        "XooloMarket: Iibsaduhu wuu aqbalay qiimahaagii '{title}': {amount} {currency}.",
        "XooloMarket: The buyer accepted your counter-offer on '{title}': {amount} {currency}.",
    ),
    "order_paid": (
        "XooloMarket: Dalabka {order} waa la bixiyay (Demo).",
        "XooloMarket: Order {order} was paid (Demo).",
    ),
    "order_received": (
        "XooloMarket: Iibsaduhu wuxuu xaqiijiyay inuu helay dalabka {order}.",
        "XooloMarket: The buyer confirmed receiving order {order}.",
    ),
    "order_completed": (
        "XooloMarket: Dalabka {order} waa dhammaaday.",
        "XooloMarket: Order {order} is complete.",
    ),
    "order_cancelled": (
        "XooloMarket: Dalabka {order} waa la joojiyay.",
        "XooloMarket: Order {order} was cancelled.",
    ),
    "order_disputed": (
        "XooloMarket: Dalabka {order} waxaa laga keenay cabasho.",
        "XooloMarket: A dispute was opened on order {order}.",
    ),
}


def compose(kind: str, **params: object) -> str:
    so, en = _MESSAGES[kind]
    return f"{so.format(**params)}\n\n{en.format(**params)}"
