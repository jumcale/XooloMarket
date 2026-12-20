import asyncio

from uvicorn.config import Config

from app.core.loop import selector_loop_factory


def test_uvicorn_resolves_custom_loop_to_a_selector_loop() -> None:
    # Mirrors `uvicorn --loop app.core.loop:selector_loop_factory`.
    factory = Config("app.main:app", loop="app.core.loop:selector_loop_factory").get_loop_factory()
    assert factory is selector_loop_factory
    loop = factory()
    try:
        assert isinstance(loop, asyncio.SelectorEventLoop)
    finally:
        loop.close()
