import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Base


async def lock[M: Base](db: AsyncSession, model: type[M], row_id: uuid.UUID) -> M | None:
    """SELECT ... FOR UPDATE, refreshing any copy already in the session so decisions use the
    locked, current row (CLAUDE.md rule 6). Lock order: listing → offer → order → delivery."""
    stmt = (
        select(model)
        .where(model.id == row_id)  # type: ignore[attr-defined]
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return (await db.execute(stmt)).scalar_one_or_none()
