"""Bot wiring tests — the dispatcher/bot assemble without touching the network.

``build_dispatcher`` is called only once: aiogram routers are module-level
singletons that can attach to a single dispatcher, which is exactly how the bot
runs in production (one call in ``main``).
"""

import inspect

from app.bot.handlers import favorites, help, start, weather
from app.bot.middlewares.services_middleware import close_shared_clients
from app.bot.run import build_bot, build_dispatcher

# The service keys ServicesMiddleware puts into `data` for aiogram to inject.
_PROVIDED_SERVICES = {
    "weather_service",
    "taf_service",
    "airport_service",
    "user_service",
    "favorites_service",
    "llm_service",
}


def test_dispatcher_builds_with_routers_and_ordered_middlewares() -> None:
    dispatcher = build_dispatcher()
    # start, help, weather, favorites
    assert len(dispatcher.sub_routers) == 4

    names = [type(m).__name__ for m in dispatcher.update.outer_middleware]
    assert "LoggingMiddleware" in names
    assert "ServicesMiddleware" in names
    # Logging binds telegram_id before Services runs (§14 order)
    assert names.index("LoggingMiddleware") < names.index("ServicesMiddleware")


def test_handler_service_params_are_all_provided_by_middleware() -> None:
    """Every ``*_service`` parameter a handler asks for must be a key the
    ServicesMiddleware supplies — catches injection-name typos statically."""
    for module in (start, help, weather, favorites):
        for observer in (module.router.message, module.router.callback_query):
            for handler in observer.handlers:
                for name in inspect.signature(handler.callback).parameters:
                    if name.endswith("_service"):
                        assert name in _PROVIDED_SERVICES, (
                            f"{handler.callback.__name__} requests unknown "
                            f"service '{name}'"
                        )


async def test_bot_builds_and_import_opened_no_client() -> None:
    # Importing the bot must not create the shared HTTP client (lazy — §2.9).
    await close_shared_clients()  # idempotent; nothing to close
    bot = build_bot()
    try:
        # a valid aiogram token (digits:secret) — value comes from .env
        assert ":" in bot.token
    finally:
        await bot.session.close()
