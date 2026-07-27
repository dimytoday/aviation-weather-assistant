"""Favorites flow: /favorites, the ⭐ Favorites button, and remove callbacks."""

import structlog
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from app.bot.keyboards.favorites import favorites_keyboard
from app.bot.keyboards.menu import FAVORITES_BUTTON
from app.bot.texts import FAVORITES_EMPTY, FAVORITES_TITLE
from app.services.favorites_service import FavoritesService
from app.services.user_service import UserService

router = Router()


async def _show_favorites(
    message: Message,
    telegram_id: int,
    user_service: UserService,
    favorites_service: FavoritesService,
) -> None:
    user = await user_service.get_or_create(telegram_id)
    favorites = await favorites_service.list_for_user(user.id)
    if not favorites:
        await message.answer(FAVORITES_EMPTY)
        return
    await message.answer(FAVORITES_TITLE, reply_markup=favorites_keyboard(favorites))


@router.message(Command("favorites"))
async def cmd_favorites(
    message: Message,
    user_service: UserService,
    favorites_service: FavoritesService,
) -> None:
    await _show_favorites(
        message, message.from_user.id, user_service, favorites_service
    )


@router.message(F.text == FAVORITES_BUTTON)
async def btn_favorites(
    message: Message,
    user_service: UserService,
    favorites_service: FavoritesService,
) -> None:
    await _show_favorites(
        message, message.from_user.id, user_service, favorites_service
    )


@router.callback_query(F.data.startswith("fav:remove:"))
async def cb_remove_favorite(
    callback: CallbackQuery,
    user_service: UserService,
    favorites_service: FavoritesService,
) -> None:
    icao = callback.data.split(":", 2)[2]
    structlog.contextvars.bind_contextvars(icao=icao)  # §2.7
    user = await user_service.get_or_create(callback.from_user.id)
    await favorites_service.remove(user.id, icao)
    favorites = await favorites_service.list_for_user(user.id)
    if isinstance(callback.message, Message):
        try:
            if favorites:
                await callback.message.edit_reply_markup(
                    reply_markup=favorites_keyboard(favorites)
                )
            else:
                await callback.message.edit_text(FAVORITES_EMPTY)
        except TelegramBadRequest:
            pass
    # toasts are plain text (no MarkdownV2), so no escaping here
    await callback.answer(f"Removed {icao} from favorites 🗑")
