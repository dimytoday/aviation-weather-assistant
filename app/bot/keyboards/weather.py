"""Inline keyboards for the weather flow (§9).

callback_data scheme: ``namespace:action:param`` (``weather:*`` / ``fav:*``),
built dynamically with InlineKeyboardBuilder.
"""

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

# Quick-pick airports offered when a weather request arrives without an ICAO.
_QUICK_PICKS = ("KJFK", "KLAX")


def manual_icao_entry_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for icao in _QUICK_PICKS:
        builder.button(text=icao, callback_data=f"weather:icao:{icao}")
    builder.button(text="✏️ Enter ICAO manually", callback_data="weather:manual")
    builder.adjust(len(_QUICK_PICKS), 1)
    return builder.as_markup()


def weather_actions_keyboard(icao: str, is_favorite: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if is_favorite:
        builder.button(text="✅ In favorites", callback_data=f"fav:noop:{icao}")
    else:
        builder.button(text="⭐ Add to favorites", callback_data=f"fav:add:{icao}")
    builder.button(text="📄 Show TAF", callback_data=f"weather:taf:{icao}")
    builder.button(text="🔄 Refresh", callback_data=f"weather:refresh:{icao}")
    builder.adjust(2, 1)
    return builder.as_markup()


def taf_back_keyboard(icao: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="⬅️ Back to METAR", callback_data=f"weather:icao:{icao}")
    return builder.as_markup()
