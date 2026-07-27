"""Weather flow: /weather, /taf, the 🌤 Weather button, manual entry, and the
inline callbacks (show/refresh METAR, show TAF, add favorite)."""

import structlog
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from app.bot.keyboards.menu import WEATHER_BUTTON
from app.bot.keyboards.weather import (
    manual_icao_entry_keyboard,
    taf_back_keyboard,
    weather_actions_keyboard,
)
from app.bot.states import WeatherStates
from app.bot.texts import (
    PROMPT_ENTER_ICAO,
    PROMPT_PICK_ICAO,
    WEATHER_SOURCE_UNAVAILABLE,
    invalid_icao,
    metar_message,
    station_not_reporting,
    taf_message,
)
from app.infrastructure.external.interfaces import WeatherSourceUnavailable
from app.services.airport_service import AirportService
from app.services.favorites_service import FavoritesService
from app.services.taf_service import TafService
from app.services.user_service import UserService
from app.services.weather_service import StationNotReporting, WeatherService
from app.utils.icao import normalize_icao, validate_icao

router = Router()


async def _weather_view(
    icao: str,
    telegram_id: int,
    weather_service: WeatherService,
    user_service: UserService,
    favorites_service: FavoritesService,
    airport_service: AirportService,
) -> tuple[str, InlineKeyboardMarkup | None]:
    """Build the METAR message and its keyboard, or an error notice + None."""
    structlog.contextvars.bind_contextvars(icao=icao)  # §2.7
    try:
        briefing = await weather_service.get_current(icao)
    except StationNotReporting:
        return station_not_reporting(icao), None
    except WeatherSourceUnavailable:
        return WEATHER_SOURCE_UNAVAILABLE, None
    airport = await airport_service.get(icao)  # best-effort header enrichment
    user = await user_service.get_or_create(telegram_id)
    favorites = await favorites_service.list_for_user(user.id)
    is_favorite = any(f.icao == icao for f in favorites)
    keyboard = weather_actions_keyboard(icao, is_favorite)
    return metar_message(briefing, airport), keyboard


async def _safe_edit(
    callback: CallbackQuery, text: str, reply_markup: InlineKeyboardMarkup | None
) -> None:
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(text, reply_markup=reply_markup)
        except TelegramBadRequest:
            pass  # e.g. "message is not modified"


# ── commands & menu buttons ──────────────────────────────────────────────────


@router.message(Command("weather"))
async def cmd_weather(
    message: Message,
    command: CommandObject,
    weather_service: WeatherService,
    user_service: UserService,
    favorites_service: FavoritesService,
    airport_service: AirportService,
) -> None:
    if not command.args:
        await message.answer(
            PROMPT_PICK_ICAO, reply_markup=manual_icao_entry_keyboard()
        )
        return
    icao = normalize_icao(command.args.split()[0])
    if not validate_icao(icao):
        await message.answer(invalid_icao(command.args))
        return
    text, keyboard = await _weather_view(
        icao,
        message.from_user.id,
        weather_service,
        user_service,
        favorites_service,
        airport_service,
    )
    await message.answer(text, reply_markup=keyboard)


@router.message(F.text == WEATHER_BUTTON)
async def btn_weather(message: Message) -> None:
    await message.answer(PROMPT_PICK_ICAO, reply_markup=manual_icao_entry_keyboard())


@router.message(Command("taf"))
async def cmd_taf(
    message: Message,
    command: CommandObject,
    taf_service: TafService,
    airport_service: AirportService,
) -> None:
    if not command.args:
        await message.answer(PROMPT_ENTER_ICAO)
        return
    icao = normalize_icao(command.args.split()[0])
    if not validate_icao(icao):
        await message.answer(invalid_icao(command.args))
        return
    structlog.contextvars.bind_contextvars(icao=icao)  # §2.7
    try:
        taf = await taf_service.get_taf(icao)
    except StationNotReporting:
        await message.answer(station_not_reporting(icao))
        return
    except WeatherSourceUnavailable:
        await message.answer(WEATHER_SOURCE_UNAVAILABLE)
        return
    airport = await airport_service.get(icao)
    await message.answer(
        taf_message(taf, airport), reply_markup=taf_back_keyboard(icao)
    )


# ── manual entry (FSM) ───────────────────────────────────────────────────────


@router.callback_query(F.data == "weather:manual")
async def cb_manual(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(WeatherStates.waiting_for_icao)
    if isinstance(callback.message, Message):
        await callback.message.answer(PROMPT_ENTER_ICAO)
    await callback.answer()


@router.message(WeatherStates.waiting_for_icao)
async def on_icao_input(
    message: Message,
    state: FSMContext,
    weather_service: WeatherService,
    user_service: UserService,
    favorites_service: FavoritesService,
    airport_service: AirportService,
) -> None:
    icao = normalize_icao(message.text or "")
    if not validate_icao(icao):
        await message.answer(invalid_icao(message.text or ""))
        return
    await state.clear()
    text, keyboard = await _weather_view(
        icao,
        message.from_user.id,
        weather_service,
        user_service,
        favorites_service,
        airport_service,
    )
    await message.answer(text, reply_markup=keyboard)


# ── inline callbacks ─────────────────────────────────────────────────────────


@router.callback_query(F.data.startswith(("weather:icao:", "weather:refresh:")))
async def cb_show_metar(
    callback: CallbackQuery,
    weather_service: WeatherService,
    user_service: UserService,
    favorites_service: FavoritesService,
    airport_service: AirportService,
) -> None:
    icao = callback.data.split(":", 2)[2]
    text, keyboard = await _weather_view(
        icao,
        callback.from_user.id,
        weather_service,
        user_service,
        favorites_service,
        airport_service,
    )
    await _safe_edit(callback, text, keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("weather:taf:"))
async def cb_show_taf(
    callback: CallbackQuery,
    taf_service: TafService,
    airport_service: AirportService,
) -> None:
    icao = callback.data.split(":", 2)[2]
    structlog.contextvars.bind_contextvars(icao=icao)  # §2.7
    try:
        taf = await taf_service.get_taf(icao)
    except StationNotReporting:
        await callback.answer("Station is not reporting.", show_alert=True)
        return
    except WeatherSourceUnavailable:
        await callback.answer("Weather source unavailable.", show_alert=True)
        return
    airport = await airport_service.get(icao)
    await _safe_edit(callback, taf_message(taf, airport), taf_back_keyboard(icao))
    await callback.answer()


@router.callback_query(F.data.startswith("fav:add:"))
async def cb_add_favorite(
    callback: CallbackQuery,
    user_service: UserService,
    favorites_service: FavoritesService,
) -> None:
    icao = callback.data.split(":", 2)[2]
    user = await user_service.get_or_create(
        callback.from_user.id,
        callback.from_user.username,
        callback.from_user.first_name,
    )
    await favorites_service.add(user.id, icao)
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_reply_markup(
                reply_markup=weather_actions_keyboard(icao, is_favorite=True)
            )
        except TelegramBadRequest:
            pass
    await callback.answer("Added to favorites ⭐")


@router.callback_query(F.data.startswith("fav:noop:"))
async def cb_noop_favorite(callback: CallbackQuery) -> None:
    await callback.answer("Already in favorites ✅")


# ── plain ICAO message (the "just send a code" flow) — registered last ───────


@router.message(F.text.regexp(r"^[A-Za-z]{4}$"))
async def on_plain_icao(
    message: Message,
    weather_service: WeatherService,
    user_service: UserService,
    favorites_service: FavoritesService,
    airport_service: AirportService,
) -> None:
    icao = normalize_icao(message.text)
    text, keyboard = await _weather_view(
        icao,
        message.from_user.id,
        weather_service,
        user_service,
        favorites_service,
        airport_service,
    )
    await message.answer(text, reply_markup=keyboard)
