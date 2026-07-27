"""Inline keyboard for the favorites list (§9)."""

from collections.abc import Sequence

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.infrastructure.db.models import FavoriteAirport


def favorites_keyboard(
    favorites: Sequence[FavoriteAirport],
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for favorite in favorites:
        # tapping the code shows its weather; the trash removes it
        builder.button(
            text=favorite.icao, callback_data=f"weather:icao:{favorite.icao}"
        )
        builder.button(text="🗑", callback_data=f"fav:remove:{favorite.icao}")
    builder.button(text="➕ Add airport", callback_data="weather:manual")
    # two per row (code + trash), then the add button on its own row
    builder.adjust(*([2] * len(favorites)), 1)
    return builder.as_markup()
