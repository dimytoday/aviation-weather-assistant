"""Human-readable formatting of parsed weather primitives.

Takes plain values (not a ``DecodedMetar``) so this stays a stdlib-only peer of
``domain``/``utils`` with no domain import. Used to build the LLM prompt now
and the API ``wind`` field / bot message later.
"""


def format_wind(
    direction: int | None, speed_kt: int, gust_kt: int | None = None
) -> str:
    """Format wind, e.g. ``"270° at 15 kt, gusting 25 kt"`` (§8 ``wind``)."""
    if speed_kt == 0 and direction is None:
        return "calm"
    heading = f"{direction:03d}°" if direction is not None else "variable"
    text = f"{heading} at {speed_kt} kt"
    if gust_kt:
        text += f", gusting {gust_kt} kt"
    return text


def format_visibility(
    visibility_sm: float, visibility_meters: int | None = None
) -> str:
    """Format visibility in the unit the station reported.

    Metres/km when the report used metres (``visibility_meters`` set), statute
    miles otherwise. ``9999``+ metres means "10 km or more".
    """
    if visibility_meters is not None:
        if visibility_meters >= 9999:
            return "10+ km"
        if visibility_meters >= 1000:
            return f"{visibility_meters / 1000:g} km"
        return f"{visibility_meters} m"
    return f"{visibility_sm:g} sm"


def format_ceiling(ceiling_ft: int | None) -> str:
    """Format ceiling height; ``None`` → ``"unlimited"``."""
    return "unlimited" if ceiling_ft is None else f"{ceiling_ft} ft"


def format_altimeter(altimeter_inhg: float | None, altimeter_hpa: int | None) -> str:
    """Format altimeter in the reported unit — hPa (``Q``) or inHg (``A``)."""
    if altimeter_hpa is not None:
        return f"{altimeter_hpa} hPa"
    if altimeter_inhg is not None:
        return f"{altimeter_inhg:.2f} inHg"
    return "N/A"


def country_flag(country_code: str | None) -> str:
    """Two-letter ISO country code → flag emoji (``"RU"`` → 🇷🇺); "" if invalid."""
    if not country_code:
        return ""
    code = country_code.strip().upper()
    if len(code) != 2 or not code.isascii() or not code.isalpha():
        return ""
    return "".join(chr(0x1F1E6 + ord(char) - ord("A")) for char in code)
