"""The initial migration upgrades and downgrades cleanly, and matches the models exactly."""

import asyncio

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from app.models import Base
from tests.conftest import TEST_DATABASE_URL, alembic_config

EXPECTED_TABLES = {
    "users", "refresh_tokens", "listings", "listing_photos", "listing_price_history",
    "seller_contacts", "listing_view_dedup", "offers", "offer_events", "orders", "order_events",
    "transporter_profiles", "delivery_requests", "delivery_events", "procurement_requests",
    "reviews", "favorites", "notifications", "reports", "ai_usage",
}  # fmt: skip


def _run(fn):  # type: ignore[no-untyped-def]
    """Run a sync inspection callback on a fresh engine (outside pytest's event loop)."""

    async def go():  # type: ignore[no-untyped-def]
        engine = create_async_engine(TEST_DATABASE_URL)
        try:
            async with engine.connect() as conn:
                return await conn.run_sync(fn)
        finally:
            await engine.dispose()

    return asyncio.run(go(), loop_factory=asyncio.SelectorEventLoop)


def _tables(conn: Connection) -> set[str]:
    return set(inspect(conn).get_table_names()) - {"alembic_version"}


def _sequence_exists(conn: Connection) -> bool:
    return bool(
        conn.execute(
            text(
                "SELECT 1 FROM pg_class WHERE relkind = 'S' AND relname = 'listing_marketplace_seq'"
            )
        ).scalar()
    )


def test_downgrade_to_base_then_upgrade_to_head() -> None:
    cfg = alembic_config()

    command.downgrade(cfg, "base")
    assert _run(_tables) == set()
    assert _run(_sequence_exists) is False

    command.upgrade(cfg, "head")
    assert _run(_tables) == EXPECTED_TABLES
    assert _run(_sequence_exists) is True


def test_models_match_migrations() -> None:
    """Autogenerate against the migrated DB finds nothing to do (no model/migration drift)."""

    def diff(conn: Connection) -> list[object]:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        return list(compare_metadata(ctx, Base.metadata))

    assert _run(diff) == []
