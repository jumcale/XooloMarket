"""In-app notifications. Rows are written inside the action's own transaction (PLAN C3), so they
appear exactly when the change they describe commits. The frontend renders `type` + `params`
through its Somali/English dictionaries (SPEC §8)."""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Notification


def notify(
    db: AsyncSession,
    user_id: uuid.UUID,
    type_: str,
    link: str | None = None,
    **params: Any,
) -> None:
    db.add(Notification(user_id=user_id, type=type_, link=link, params=_jsonable(params)))


def _jsonable(params: dict[str, Any]) -> dict[str, Any]:
    return {
        k: (str(v) if not isinstance(v, (str, int, float, bool, type(None))) else v)
        for k, v in params.items()
    }
