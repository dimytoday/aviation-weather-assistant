"""/help handler and the ℹ️ Help menu button."""

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from app.bot.keyboards.menu import HELP_BUTTON
from app.bot.texts import HELP

router = Router()


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP)


@router.message(F.text == HELP_BUTTON)
async def btn_help(message: Message) -> None:
    await message.answer(HELP)
