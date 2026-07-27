"""Bot command menu registered with Telegram (the "/" autocomplete list, §9)."""

from aiogram import Bot
from aiogram.types import BotCommand

BOT_COMMANDS = [
    BotCommand(command="start", description="Start and show the menu"),
    BotCommand(command="weather", description="Current weather for an ICAO"),
    BotCommand(command="taf", description="TAF forecast for an ICAO"),
    BotCommand(command="favorites", description="Your saved airports"),
    BotCommand(command="help", description="How to use the bot"),
]


async def set_bot_commands(bot: Bot) -> None:
    await bot.set_my_commands(BOT_COMMANDS)
