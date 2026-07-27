"""Persistent reply keyboard (§9)."""

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

WEATHER_BUTTON = "🌤 Weather"
FAVORITES_BUTTON = "⭐ Favorites"
HELP_BUTTON = "ℹ️ Help"

main_menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text=WEATHER_BUTTON), KeyboardButton(text=FAVORITES_BUTTON)],
        [KeyboardButton(text=HELP_BUTTON)],
    ],
    resize_keyboard=True,
)
