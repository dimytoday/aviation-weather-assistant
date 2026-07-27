r"""MarkdownV2 escaping for Telegram bot messages (§2.10).

MarkdownV2 is strict: a single unescaped special character makes Telegram
reject the whole message with HTTP 400. Every dynamic value must go through one
of these before being placed in a message:

- ``escape_markdown_v2`` for text OUTSIDE a code span (the full 18-char set).
- ``escape_code_span`` for text INSIDE backticks, where only ``\`` and backtick
  need escaping — and the backslash must be escaped first, or the escape we add
  for a backtick would itself get doubled.

ICAO codes are NOT escaped — they are guaranteed ``[A-Z]{4}`` after
``validate_icao`` and contain no special characters.
"""

# The 18 characters Telegram requires escaped in normal MarkdownV2 text.
_MARKDOWN_V2_SPECIALS = frozenset(r"_*[]()~`>#+-=|{}.!")

# Telegram hard message limit (characters).
TELEGRAM_MESSAGE_LIMIT = 4096


def escape_markdown_v2(text: str) -> str:
    """Backslash-escape every MarkdownV2 special char in ``text``.

    Single pass, character by character — order-safe (no double-escaping),
    since the result is built into a fresh string.
    """
    return "".join(f"\\{ch}" if ch in _MARKDOWN_V2_SPECIALS else ch for ch in text)


def escape_code_span(text: str) -> str:
    r"""Escape ``text`` for use inside a MarkdownV2 code span (backticks).

    Only ``\`` and backtick are special inside a code span. Backslash is
    replaced FIRST so the backslashes added for backticks are not re-escaped.
    """
    return text.replace("\\", "\\\\").replace("`", "\\`")


def truncate_for_telegram(text: str, limit: int = TELEGRAM_MESSAGE_LIMIT) -> str:
    """Truncate to ``limit`` chars, ending with a single ``…`` if shortened.

    Uses the one-character ellipsis ``…`` (not ``...``) so truncation never
    introduces unescaped ``.`` specials.
    """
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"
