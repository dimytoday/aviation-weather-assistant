"""Production webhook app (aiohttp) — §2.3.

``secret_token`` is mandatory: aiogram verifies the
``X-Telegram-Bot-Api-Secret-Token`` header, so a forged POST to the (secret)
webhook path is rejected. Resource cleanup is attached to the aiohttp app's
``on_cleanup`` (not an outer try/finally), because ``web.run_app`` owns the loop
and signal handling (§2.3).
"""

from aiogram import Bot, Dispatcher
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

from app.bot.commands import set_bot_commands
from app.bot.middlewares.services_middleware import close_shared_clients
from app.config import settings


def create_webhook_app(
    bot: Bot, dispatcher: Dispatcher, secret_token: str
) -> web.Application:
    app = web.Application()
    SimpleRequestHandler(
        dispatcher=dispatcher, bot=bot, secret_token=secret_token
    ).register(app, path=settings.telegram_webhook_path)
    setup_application(app, dispatcher, bot=bot)

    async def _on_startup(_: web.Application) -> None:
        # set the webhook from inside run_app's loop so the bot session is
        # bound to the loop that will serve updates
        await bot.set_webhook(
            url=f"{settings.telegram_webhook_url}{settings.telegram_webhook_path}",
            secret_token=secret_token,
            drop_pending_updates=True,
        )
        await set_bot_commands(bot)

    async def _on_cleanup(_: web.Application) -> None:
        await close_shared_clients()
        await bot.session.close()

    app.on_startup.append(_on_startup)
    app.on_cleanup.append(_on_cleanup)
    return app
