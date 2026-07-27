"""Webhook secret-token gate (§2.3, §15).

Verifies create_webhook_app rejects a POST that lacks the correct
``X-Telegram-Bot-Api-Secret-Token`` header. set_webhook is mocked so the test
never calls Telegram; a bare Dispatcher is used (the real routers are singletons
attached elsewhere), which is fine — the secret check happens before dispatch.
"""

from unittest.mock import AsyncMock

import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiohttp.test_utils import TestClient, TestServer

from app.bot import webhook as webhook_mod
from app.config import settings

_PATH = "/webhook/acceptance"
_SECRET = "top-secret-token"


# the "correct secret" probe sends a minimal update aiogram flags as unknown —
# intentional; we are testing the secret gate, not update routing
@pytest.mark.filterwarnings("ignore::RuntimeWarning")
async def test_webhook_rejects_bad_or_missing_secret_token(monkeypatch) -> None:
    monkeypatch.setattr(settings, "telegram_webhook_path", _PATH)
    bot = Bot(
        "123456789:AAFakeTokenForWebhookTest_0123456789abcd",
        default=DefaultBotProperties(parse_mode=ParseMode.MARKDOWN_V2),
    )
    # never hit Telegram from on_startup
    monkeypatch.setattr(bot, "set_webhook", AsyncMock())
    monkeypatch.setattr(bot, "set_my_commands", AsyncMock())
    dispatcher = Dispatcher(storage=MemoryStorage())
    app = webhook_mod.create_webhook_app(bot, dispatcher, secret_token=_SECRET)

    async with TestClient(TestServer(app)) as client:
        # missing header → rejected
        missing = await client.post(_PATH, json={"update_id": 1})
        assert missing.status == 401

        # wrong secret → rejected
        wrong = await client.post(
            _PATH,
            json={"update_id": 1},
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
        )
        assert wrong.status == 401

        # correct secret → passes the gate (empty update, no handler → 200)
        ok = await client.post(
            _PATH,
            json={"update_id": 2},
            headers={"X-Telegram-Bot-Api-Secret-Token": _SECRET},
        )
        assert ok.status == 200
