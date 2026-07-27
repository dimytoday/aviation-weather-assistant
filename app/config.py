"""Application settings — the full §6 set (Phase 5).

Fail-fast: ``database_url``, ``telegram_bot_token`` and ``llm_api_key`` have no
default, so ``Settings()`` raises at import if they are missing (§6 practice
#2). Secrets are ``SecretStr`` so they are masked in ``repr``/logs (§6 #3).
The webhook settings are required only when ``ENVIRONMENT=production`` — enforced
by a ``model_validator`` rather than a flat ``Field(...)`` so a dev run without a
public domain does not break (§6 #2).

The test database is NOT configured here or in ``.env`` — ``conftest.py``
derives its URL from ``database_url`` (swapping the db name). ``extra="ignore"``
tolerates any other keys that happen to sit in ``.env``.
"""

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # ── Application ──────────────────────────────────────────────────────
    environment: str = "development"
    debug: bool = False
    log_level: str = "INFO"

    # ── Database ─────────────────────────────────────────────────────────
    database_url: SecretStr
    database_pool_size: int = 5

    # ── Telegram ─────────────────────────────────────────────────────────
    telegram_bot_token: SecretStr
    telegram_webhook_url: str | None = None
    telegram_webhook_path: str | None = None
    telegram_webhook_secret: SecretStr | None = None
    telegram_webhook_port: int = 8080

    # ── LLM (Google Gemini) ──────────────────────────────────────────────
    llm_api_key: SecretStr
    llm_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: float = 5.0

    # ── Weather source ───────────────────────────────────────────────────
    weather_api_base_url: str = "https://aviationweather.gov/api/data"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def is_development(self) -> bool:
        return self.environment == "development"

    @model_validator(mode="after")
    def _require_webhook_settings_in_production(self) -> "Settings":
        if self.environment != "production":
            return self
        missing: list[str] = []
        if not self.telegram_webhook_url:
            missing.append("TELEGRAM_WEBHOOK_URL")
        if not self.telegram_webhook_path:
            missing.append("TELEGRAM_WEBHOOK_PATH")
        if (
            self.telegram_webhook_secret is None
            or not self.telegram_webhook_secret.get_secret_value()
        ):
            missing.append("TELEGRAM_WEBHOOK_SECRET")
        if missing:
            raise ValueError(
                f"{', '.join(missing)} required when ENVIRONMENT=production"
            )
        return self


settings = Settings()
