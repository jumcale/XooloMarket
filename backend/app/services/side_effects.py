"""Side effects that run after a successful commit and never fail the request (CLAUDE.md rule 6).

Services collect effects while they work, commit, then call `run()`. If the transaction fails, the
effects are simply dropped.
"""

import logging
from collections.abc import Awaitable, Callable

from app.integrations import whatsapp

logger = logging.getLogger("app.side_effects")

Effect = Callable[[], Awaitable[object]]


class AfterCommit:
    def __init__(self) -> None:
        self._effects: list[tuple[str, Effect]] = []

    def add(self, name: str, effect: Effect) -> None:
        self._effects.append((name, effect))

    def whatsapp(self, phone: str | None, kind: str, **params: object) -> None:
        if not phone:
            return
        body = whatsapp.compose(kind, **params)
        self.add(f"whatsapp:{kind}", lambda: whatsapp.send_text(phone, body))

    @property
    def names(self) -> list[str]:
        return [name for name, _ in self._effects]

    async def run(self) -> None:
        for name, effect in self._effects:
            try:
                await effect()
            except Exception as exc:  # an effect must never break the response
                logger.warning(
                    "side_effect_failed", extra={"effect": name, "error": type(exc).__name__}
                )
        self._effects.clear()
