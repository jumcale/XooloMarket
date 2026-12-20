"""Ops probes. Served at the root (not /api/v1) so container and proxy health checks stay stable."""

import logging

from fastapi import APIRouter
from sqlalchemy import text

from app.core.db import get_engine
from app.core.errors import AppError

router = APIRouter(tags=["ops"])
logger = logging.getLogger("app.health")


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
async def readyz() -> dict[str, str]:
    try:
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:
        logger.warning("readyz_db_unreachable", extra={"error_type": type(exc).__name__})
        raise AppError("db_unavailable", "Database is not reachable", status_code=503) from exc
    return {"status": "ready"}
