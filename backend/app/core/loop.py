"""Event-loop factory for uvicorn on Windows.

psycopg 3's async driver can't use Windows' default ProactorEventLoop, so local dev on Windows runs
uvicorn with `--loop app.core.loop:selector_loop_factory`. Uvicorn calls a custom `--loop` target
with no arguments and expects a new event loop back. On Linux (Docker, CI) a SelectorEventLoop is
what uvicorn uses anyway.
"""

import asyncio


def selector_loop_factory() -> asyncio.AbstractEventLoop:
    return asyncio.SelectorEventLoop()
