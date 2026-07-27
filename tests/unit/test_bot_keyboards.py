"""Unit tests for bot keyboards — button text and callback_data (§9)."""

from types import SimpleNamespace

from app.bot.keyboards.favorites import favorites_keyboard
from app.bot.keyboards.menu import main_menu
from app.bot.keyboards.weather import (
    manual_icao_entry_keyboard,
    taf_back_keyboard,
    weather_actions_keyboard,
)


def _flat(markup):
    return [btn for row in markup.inline_keyboard for btn in row]


def test_main_menu_has_three_buttons() -> None:
    labels = [b.text for row in main_menu.keyboard for b in row]
    assert labels == ["🌤 Weather", "⭐ Favorites", "ℹ️ Help"]
    assert main_menu.resize_keyboard is True


def test_manual_icao_entry_keyboard() -> None:
    buttons = _flat(manual_icao_entry_keyboard())
    by_data = {b.callback_data: b.text for b in buttons}
    assert by_data["weather:icao:KJFK"] == "KJFK"
    assert by_data["weather:icao:KLAX"] == "KLAX"
    assert by_data["weather:manual"] == "✏️ Enter ICAO manually"


def test_weather_actions_keyboard_not_favorite() -> None:
    buttons = _flat(weather_actions_keyboard("KJFK", is_favorite=False))
    by_data = {b.callback_data: b.text for b in buttons}
    assert by_data["fav:add:KJFK"] == "⭐ Add to favorites"
    assert by_data["weather:taf:KJFK"] == "📄 Show TAF"
    assert by_data["weather:refresh:KJFK"] == "🔄 Refresh"
    assert "fav:noop:KJFK" not in by_data


def test_weather_actions_keyboard_favorite() -> None:
    buttons = _flat(weather_actions_keyboard("KJFK", is_favorite=True))
    by_data = {b.callback_data: b.text for b in buttons}
    assert by_data["fav:noop:KJFK"] == "✅ In favorites"
    assert "fav:add:KJFK" not in by_data


def test_taf_back_keyboard() -> None:
    buttons = _flat(taf_back_keyboard("KJFK"))
    assert len(buttons) == 1
    assert buttons[0].text == "⬅️ Back to METAR"
    assert buttons[0].callback_data == "weather:icao:KJFK"


def test_favorites_keyboard() -> None:
    favorites = [SimpleNamespace(icao="KJFK"), SimpleNamespace(icao="KLAX")]
    buttons = _flat(favorites_keyboard(favorites))
    by_data = {b.callback_data: b.text for b in buttons}
    assert by_data["weather:icao:KJFK"] == "KJFK"
    assert by_data["fav:remove:KJFK"] == "🗑"
    assert by_data["weather:icao:KLAX"] == "KLAX"
    assert by_data["fav:remove:KLAX"] == "🗑"
    assert by_data["weather:manual"] == "➕ Add airport"
