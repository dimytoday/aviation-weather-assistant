"""Unit tests for the fail-fast settings model (§6, §14 Phase 5)."""

import pytest
from pydantic import ValidationError

from app.config import Settings

# Values to satisfy the three required secrets when we are not testing them.
_REQUIRED = {
    "database_url": "postgresql+asyncpg://u:p@localhost:5432/db",
    "telegram_bot_token": "bot-token-123",
    "llm_api_key": "llm-key-456",
}


def _clear_required(monkeypatch: pytest.MonkeyPatch) -> None:
    for env_name in ("DATABASE_URL", "TELEGRAM_BOT_TOKEN", "LLM_API_KEY"):
        monkeypatch.delenv(env_name, raising=False)


def test_missing_required_secrets_fail_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_required(monkeypatch)
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None)
    message = str(exc.value)
    assert "database_url" in message
    assert "telegram_bot_token" in message
    assert "llm_api_key" in message


def test_defaults_preserved() -> None:
    settings = Settings(_env_file=None, **_REQUIRED)
    assert settings.environment == "development"
    assert settings.debug is False
    assert settings.log_level == "INFO"
    assert settings.database_pool_size == 5
    assert settings.telegram_webhook_port == 8080
    assert settings.llm_model == "gemini-2.5-flash"
    assert settings.llm_timeout_seconds == 5.0
    assert settings.weather_api_base_url == "https://aviationweather.gov/api/data"
    assert settings.is_development is True
    assert settings.is_production is False


def test_secrets_are_masked_in_repr() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://user:supersecret@host/db",
        telegram_bot_token="tok-abc-xyz",
        llm_api_key="llm-secret-key",
    )
    text = repr(settings)
    assert "supersecret" not in text
    assert "tok-abc-xyz" not in text
    assert "llm-secret-key" not in text
    # but the real value is still retrievable
    assert settings.telegram_bot_token.get_secret_value() == "tok-abc-xyz"


def test_production_requires_webhook_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for env_name in (
        "TELEGRAM_WEBHOOK_URL",
        "TELEGRAM_WEBHOOK_PATH",
        "TELEGRAM_WEBHOOK_SECRET",
    ):
        monkeypatch.delenv(env_name, raising=False)
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None, environment="production", **_REQUIRED)
    message = str(exc.value)
    assert "TELEGRAM_WEBHOOK_URL" in message
    assert "TELEGRAM_WEBHOOK_PATH" in message
    assert "TELEGRAM_WEBHOOK_SECRET" in message


def test_production_with_webhook_settings_is_valid() -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        telegram_webhook_url="https://bot.example.com",
        telegram_webhook_path="/webhook/secret-path",
        telegram_webhook_secret="hook-secret",
        **_REQUIRED,
    )
    assert settings.is_production is True
    assert settings.telegram_webhook_secret.get_secret_value() == "hook-secret"


def test_development_does_not_require_webhook_settings() -> None:
    # No webhook values, environment=development → must not raise.
    settings = Settings(_env_file=None, environment="development", **_REQUIRED)
    assert settings.telegram_webhook_url is None
