"""/start handler."""

from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message

from app.bot.keyboards.menu import main_menu
from app.bot.texts import WELCOME
from app.services.user_service import UserService

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message, user_service: UserService) -> None:
    user = message.from_user
    if user is not None:
        await user_service.get_or_create(user.id, user.username, user.first_name)
    await message.answer(WELCOME, reply_markup=main_menu)
