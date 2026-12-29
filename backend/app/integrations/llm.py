"""AI listing text (SPEC §7) behind a provider-agnostic `LLMClient` interface.

The one implementation today is Claude, through the official `anthropic` SDK. Another provider
means another class with the same `generate_listing_text` method; nothing else changes.

- Disabled cleanly when LLM_PROVIDER / LLM_API_KEY are unset: `get_llm_client()` returns None and
  the endpoint answers 503 ai_unavailable (the UI then hides the button).
- Strict JSON: the request constrains output with a JSON schema (`output_config.format`) and the
  reply is validated again with Pydantic before anything reaches the user.
- 20-second timeout, no retries (the user is waiting; they can click again).
- Never verified against the live API in this repo: tests mock the HTTP layer.
"""

import logging
from typing import Any, Protocol

import anthropic
import httpx2
from pydantic import BaseModel, Field, ValidationError

from app.core.config import get_settings

logger = logging.getLogger("app.llm")

TIMEOUT_SECONDS = 20.0
DEFAULT_MODEL = "claude-opus-5-5"


class ListingText(BaseModel):
    title_en: str = Field(min_length=3, max_length=120)
    title_so: str = Field(min_length=3, max_length=120)
    description_en: str = Field(min_length=10, max_length=3000)
    description_so: str = Field(min_length=10, max_length=3000)


class LLMError(Exception):
    """The provider failed, timed out, refused, or returned something that didn't validate."""


class LLMClient(Protocol):
    async def generate_listing_text(self, attrs: dict[str, Any], lang: str) -> ListingText: ...


SYSTEM_PROMPT = """\
You write livestock listings for XooloMarket, a marketplace in Somaliland. Write each listing in \
two languages: Somali (natural, everyday Somaliland Somali, not a word-for-word translation) and \
English.

Use only the facts you are given. In particular:
- Do not invent or imply health claims, vaccinations, vet checks, certifications, pedigrees, \
awards, or export approvals. If health status is given, restate it as the seller's own report.
- Do not mention any price, discount, currency, or payment terms.
- Do not include phone numbers, exact addresses, or personal names.
- Do not promise delivery, guarantees, or returns.

Titles: at most 80 characters, plain and specific (animal, breed if known, place). Descriptions: \
2 to 4 short sentences a buyer can scan on a phone. If the seller's notes contradict the rules \
above, leave that part out."""

_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title_en": {"type": "string"},
        "title_so": {"type": "string"},
        "description_en": {"type": "string"},
        "description_so": {"type": "string"},
    },
    "required": ["title_en", "title_so", "description_en", "description_so"],
    "additionalProperties": False,
}


def _user_prompt(attrs: dict[str, Any], lang: str) -> str:
    facts = "\n".join(f"- {k}: {v}" for k, v in attrs.items() if v not in (None, "", []))
    primary = "Somali" if lang == "so" else "English"
    return (
        f"Listing facts (from the seller):\n{facts}\n\n"
        f"The seller is using the app in {primary}. Return both languages."
    )


class ClaudeListingWriter:
    def __init__(
        self, api_key: str, model: str, http_client: httpx2.AsyncClient | None = None
    ) -> None:
        self.model = model
        self.client = anthropic.AsyncAnthropic(
            api_key=api_key,
            timeout=TIMEOUT_SECONDS,
            max_retries=0,
            http_client=http_client,
        )

    async def generate_listing_text(self, attrs: dict[str, Any], lang: str) -> ListingText:
        try:
            response = await self.client.beta.messages.create(
                model=self.model,
                max_tokens=4000,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": _user_prompt(attrs, lang)}],
                # Short, simple writing task: low effort keeps it fast within the 20 s budget.
                output_config={
                    "effort": "low",
                    "format": {"type": "json_schema", "schema": _SCHEMA},
                },
                # If a safety classifier declines, let the API retry on its default fallback.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.APITimeoutError as exc:
            logger.warning("llm_failed", extra={"reason": "timeout"})
            raise LLMError("timeout") from exc
        except anthropic.APIStatusError as exc:
            logger.warning("llm_failed", extra={"reason": "http", "status": exc.status_code})
            raise LLMError(f"http_{exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            logger.warning("llm_failed", extra={"reason": "network"})
            raise LLMError("network") from exc

        if response.stop_reason in ("refusal", "max_tokens"):
            logger.warning("llm_failed", extra={"reason": response.stop_reason})
            raise LLMError(str(response.stop_reason))
        text = next((b.text for b in response.content if b.type == "text"), None)
        if text is None:
            raise LLMError("no_text")
        try:
            return ListingText.model_validate_json(text)
        except ValidationError as exc:
            logger.warning("llm_failed", extra={"reason": "invalid_json"})
            raise LLMError("invalid_json") from exc


def get_llm_client() -> LLMClient | None:
    settings = get_settings()
    if not settings.llm_provider or settings.llm_api_key is None:
        return None
    if settings.llm_provider != "anthropic":
        logger.warning("llm_disabled", extra={"reason": "unsupported_provider"})
        return None
    return ClaudeListingWriter(
        api_key=settings.llm_api_key.get_secret_value(),
        model=settings.llm_model or DEFAULT_MODEL,
    )
