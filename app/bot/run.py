"""Bot entrypoint — polling in development, webhook in production (§2.3).

Mode is chosen by ``ENVIRONMENT`` alone:
- development → ``delete_webhook`` (defensive, Telegram forbids getUpdates while a
  webhook is set) then ``start_polling``, with resource cleanup in try/finally;
- production → ``web.run_app`` on the webhook app, whose ``on_startup`` sets the
  webhook and whose ``on_cleanup`` closes resources (the blocking ``run_app``
  owns the loop, so cleanup cannot hang on an outer try/finally).
"""

import asyncio

import structlog
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiohttp import web

from app.bot.commands import set_bot_commands
from app.bot.handlers import favorites, help, start, weather
from app.bot.middlewares.logging_middleware import LoggingMiddleware
from app.bot.middlewares.services_middleware import (
    ServicesMiddleware,
    close_shared_clients,
)
from app.bot.webhook import create_webhook_app
from app.config import settings
from app.logging import configure_logging

logger = structlog.get_logger(__name__)


def build_bot() -> Bot:
    return Bot(
        token=settings.telegram_bot_token.get_secret_value(),
        default=DefaultBotProperties(parse_mode=ParseMode.MARKDOWN_V2),
    )


def build_dispatcher() -> Dispatcher:
    dispatcher = Dispatcher(storage=MemoryStorage())
    # order matters: Logging binds telegram_id, then Services provides the DI
    dispatcher.update.outer_middleware(LoggingMiddleware())
    dispatcher.update.outer_middleware(ServicesMiddleware())
    dispatcher.include_router(start.router)
    dispatcher.include_router(help.router)
    dispatcher.include_router(weather.router)
    dispatcher.include_router(favorites.router)
    return dispatcher


async def _run_polling(bot: Bot, dispatcher: Dispatcher) -> None:
    try:
        # defensive: Telegram forbids getUpdates while a webhook is set
        await bot.delete_webhook(drop_pending_updates=True)
        await set_bot_commands(bot)
        await dispatcher.start_polling(bot)
    finally:
        await close_shared_clients()
        await bot.session.close()


def main() -> None:
    configure_logging()
    bot = build_bot()
    dispatcher = build_dispatcher()
    if settings.is_production:
        logger.info("bot_starting", mode="webhook")
        secret = settings.telegram_webhook_secret.get_secret_value()
        web.run_app(
            create_webhook_app(bot, dispatcher, secret),
            host="0.0.0.0",
            port=settings.telegram_webhook_port,
        )
    else:
        logger.info("bot_starting", mode="polling")
        asyncio.run(_run_polling(bot, dispatcher))


if __name__ == "__main__":
    main()
