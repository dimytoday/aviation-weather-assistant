<div align="center">

# ✈ &nbsp; A V I A T I O N &nbsp; W E A T H E R &nbsp; A S S I S T A N T &nbsp; ✈

### Decode the sky — raw METAR & TAF turned into plain English

*A Telegram bot and REST API that translate aviation weather reports and classify flight conditions as VFR, MVFR, IFR or LIFR — built with FastAPI, aiogram, PostgreSQL and Google Gemini.*

<br>

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![aiogram](https://img.shields.io/badge/aiogram-3.x-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-D71F00?style=for-the-badge&logo=sqlalchemy&logoColor=white)

![Pydantic](https://img.shields.io/badge/Pydantic-v2-E92063?style=for-the-badge&logo=pydantic&logoColor=white)
![Gemini](https://img.shields.io/badge/Google_Gemini-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/tests-239_passing-2EA043?style=for-the-badge&logo=pytest&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-A87E38?style=for-the-badge)

<br>

**[Overview](#-overview)** · **[Highlights](#-highlights)** · **[Tech stack](#-tech-stack)** · **[Architecture](#-architecture)** · **[Quick start](#-quick-start-docker)** · **[API](#-api-reference)** · **[Data model](#-data-model)** · **[Flight categories](#-flight-categories)**

</div>

---

## ✦ Overview

**Aviation Weather Assistant** takes the terse, coded weather reports pilots rely on — **METAR** (current conditions) and **TAF** (forecasts) — and turns them into clear English, then classifies the flight conditions as **VFR / MVFR / IFR / LIFR** using FAA ceiling-and-visibility rules (the more restrictive parameter wins).

One business core is exposed through **two interfaces**: a **Telegram bot** (aiogram — polling in dev, webhook in prod) and a documented **REST API** (FastAPI, `/v1`). Weather comes from **[aviationweather.gov](https://aviationweather.gov)** (NOAA) — free, no key, worldwide — and the plain-language rewrite comes from **Google Gemini**, with a deterministic template fallback when the LLM is unavailable. Crucially, **every number is extracted by code, never invented by the LLM** — a deliberate choice for a safety-relevant domain.

> 🤖 **Bot** → Telegram &nbsp;·&nbsp; 🌐 **API** → `http://localhost:8000` &nbsp;·&nbsp; 📖 **Swagger** → `http://localhost:8000/docs` &nbsp;·&nbsp; ❤️ **Health** → `/health`

> ⚠️ **For informational and educational purposes only — not for actual flight planning.** Always consult official aviation weather services.

A sample `/weather KJFK` reply:

```
🛫 John F Kennedy Intl (KJFK · JFK) 🇺🇸 — 🟢 VFR

Winds are light from the west with 10 miles of visibility and clear skies — comfortable VFR conditions.

📋 Full decode:
METAR — routine scheduled report
Station: KJFK
Observed: day 25 of the month at 11:51 UTC
Wind: from 270° at 10 kt
Visibility: 10 statute miles
Few clouds at 25000 ft
Temperature: 24°C, dewpoint: 17°C
Altimeter (QNH): 30.00 inHg

Raw METAR: KJFK 251151Z 27010KT 10SM FEW250 24/17 A3000

⚠️ Informational only — not for flight planning.
```

<!-- Tip: record a short screen capture of the bot (/start → 🌤 Weather → KJFK → 📄 Show TAF),
     save it to docs/demo.gif and uncomment the line below for an animated preview. -->
<!-- <div align="center"><img src="docs/demo.gif" alt="Aviation Weather Assistant bot demo" width="100%"></div> -->

---

## ✦ Highlights

### 📱 Telegram bot
- **Menu-driven UX** — persistent reply keyboard (🌤 Weather · ⭐ Favorites · ℹ️ Help) plus `/start`, `/weather`, `/taf`, `/favorites`, `/help` commands (registered as Telegram autocomplete)
- **Frictionless lookup** — quick-pick airports, or free-text ICAO entry via an FSM prompt; send a bare `KJFK` and it just works
- **Inline actions** — ⭐ Add to favorites · 📄 Show TAF · 🔄 Refresh · ⬅️ Back to METAR, all in-place edits
- **Favorites** — save airports and re-check them in a tap
- **MarkdownV2-safe** — every dynamic value is escaped; raw reports render in monospace
- **Dev & prod modes** — long-polling locally, webhook with a secret-token check in production, chosen by `ENVIRONMENT` alone

### 🌐 REST API
- **Versioned `/v1`** with interactive **Swagger UI** at `/docs`
- **Current weather** — decoded fields, flight category, airport identity, and a full group-by-group decode
- **TAF forecast** — flight category per changing period
- **Category-only** endpoint for lightweight polling
- **Users & favorites** — create/update a user, list/add/remove favorites
- **Honest status codes** — `400` invalid ICAO · `404` station not reporting · `503` source down (with stale-cache fallback)

### 🧭 Decoding & safety
- **Deterministic parser** — wind, visibility and ceiling are extracted by code; **the LLM only rewrites, never computes** (safety-critical)
- **Full group-by-group decode** — every block explained: wind + variation, RVR, present weather, clouds (CB/TCU), temp/dew, altimeter, `NOSIG`/`BECMG`/`TEMPO`, runway state, and **RMK** groups (SLP, QFE, `AO1/AO2`, T-group, sensor flags). Unknown groups are shown verbatim, never dropped
- **FAA flight-category classification** — VFR/MVFR/IFR/LIFR, worst parameter wins, colour-coded 🟢🔵🔴🟣
- **Gemini summaries with graceful fallback** — a timeout-bounded call that can never break the flow; on any failure it degrades to a deterministic template
- **Unit-aware rendering** — shows what the station actually reported (hPa & metres for `Q`/metric stations, inHg & statute miles otherwise)
- **Airport identity** — resolves the ICAO to airport name, IATA code and country flag (e.g. `John F Kennedy Intl (KJFK · JFK) 🇺🇸`)
- **Postgres cache** — 10-minute TTL, with a **stale-data fallback** when the weather source is briefly unavailable

---

## ✦ Tech stack

| Layer | Technologies |
|---|---|
| **Core** | Python 3.12+ · [FastAPI](https://fastapi.tiangolo.com/) · [aiogram 3](https://docs.aiogram.dev/) (Telegram) |
| **Data** | [PostgreSQL 16](https://www.postgresql.org/) · [SQLAlchemy 2.0](https://www.sqlalchemy.org/) (async) · [asyncpg](https://github.com/MagicStack/asyncpg) · [Alembic](https://alembic.sqlalchemy.org/) |
| **Contracts** | [Pydantic v2](https://docs.pydantic.dev/) · pydantic-settings |
| **Intelligence** | [Google Gemini](https://ai.google.dev/) (`google-genai`) — plain-English summaries, with a template fallback |
| **Weather source** | [aviationweather.gov](https://aviationweather.gov) (NOAA) — free, no key, worldwide |
| **Observability** | [structlog](https://www.structlog.org/) — structured logs with `telegram_id` / `icao` bound via contextvars |
| **HTTP** | [httpx](https://www.python-httpx.org/) (shared pooled async client) |
| **Tooling** | [uv](https://github.com/astral-sh/uv) (deps) · [Ruff](https://docs.astral.sh/ruff/) (lint + format) · [pytest](https://docs.pytest.org/) + pytest-asyncio · [respx](https://lundberg.github.io/respx/) |
| **Infra** | Docker (multi-stage, non-root) + Docker Compose (Postgres · migrate · api · bot) |

---

## ✦ Architecture

A modular monolith with a strictly layered core. The bot and the API are **thin adapters over the same `services/`** — no HTTP hops between them, one database, one weather client, one LLM.

```mermaid
flowchart LR
    subgraph Clients
        TG["📱 Telegram user"]
        HTTP["🌐 API client"]
    end

    subgraph App["Aviation Weather Assistant"]
        direction TB
        Bot["Telegram bot<br/>(aiogram)"]
        API["REST API<br/>(FastAPI · /v1)"]
        SVC["services/<br/>weather · taf · llm<br/>airport · user · favorites"]
        INFRA["infrastructure/<br/>parsers · decoder<br/>repositories · clients"]
        Bot --> SVC
        API --> SVC
        SVC --> INFRA
    end

    DB[("PostgreSQL<br/>cache · users · favorites")]
    WX["aviationweather.gov<br/>NOAA — METAR/TAF"]
    LLM["Google Gemini<br/>plain-English"]

    TG --> Bot
    HTTP --> API
    INFRA --> DB
    INFRA --> WX
    INFRA --> LLM
```

**Layering** — dependencies point inward, `domain ← services ← infrastructure`, with `api/` and `bot/` on top:

- **`domain/`** — framework-free heart: `entities` (frozen dataclasses), `enums`, and `rules` (the FAA classifier). No SQLAlchemy, no Pydantic, no I/O
- **`services/`** — orchestration: fetch → parse → classify → summarize → cache (`weather`, `taf`, `llm`, `airport`, `user`, `favorites`)
- **`infrastructure/`** — the outside world: `db/` (models + repositories), `external/` (weather client, Gemini client, METAR/TAF parsers, full decoder)
- **`api/`** — FastAPI routers, dependency wiring, Pydantic schemas
- **`bot/`** — aiogram handlers, keyboards, middlewares, MarkdownV2 texts
- **`utils/`** — formatting, ICAO validation, Telegram escaping, time

**Three data models, on purpose** — the same weather report is represented three ways so each layer stays decoupled: **ORM** (how it's stored) → **domain entity** (what `services/` work with) → **Pydantic schema** (what the client sees). Conversions are explicit (`from_domain` / `from_orm_model`), never leaked across a boundary.

---

## ✦ How a weather request flows

Deterministic where it matters, resilient where the network isn't. Numbers come from the parser; the LLM only phrases them; every external dependency has a fallback.

```mermaid
sequenceDiagram
    participant U as User / API client
    participant S as WeatherService
    participant C as Postgres cache
    participant W as aviationweather.gov
    participant P as Deterministic parser
    participant L as Gemini LLM

    U->>S: get_current(ICAO)
    S->>C: fresh row? (< 10 min)
    alt cache hit
        C-->>S: cached briefing
        S-->>U: briefing · is_stale = false
    else miss / expired
        S->>W: fetch raw METAR
        alt source unavailable
            W--xS: error
            S->>C: any row at all?
            C-->>S: expired row
            S-->>U: briefing · is_stale = true
        else raw report returned
            W-->>S: raw METAR text
            S->>P: parse wind / vis / ceiling → classify
            P-->>S: DecodedMetar + flight category
            S->>L: summarize (timeout-bounded)
            alt LLM responds
                L-->>S: plain-English summary
            else timeout / error
                S->>S: deterministic template
            end
            S->>C: upsert (TTL 10 min)
            S-->>U: briefing · is_stale = false
        end
    end
```

- **Numbers are never LLM-generated** — `parse_metar` owns wind/visibility/ceiling and the flight-category classification runs on those parsed values
- **The LLM can't break a request** — the call is wrapped in `asyncio.wait_for`; any exception logs a warning and returns a template summary tagged `TEMPLATE`
- **The source going down isn't fatal** — an expired cache row is served with `is_stale = true`; only a total absence of data becomes a `503`

---

## ✦ Project structure

```
aviation-weather-assistant/
├── app/
│   ├── api/                     # FastAPI adapter
│   │   ├── v1/routers/          #   weather · users endpoints
│   │   ├── v1/schemas/          #   Pydantic request/response contracts
│   │   ├── deps.py              #   dependency wiring (no DI framework)
│   │   └── health.py
│   ├── bot/                     # aiogram adapter
│   │   ├── handlers/            #   start · help · weather · favorites
│   │   ├── keyboards/           #   reply menu + inline actions
│   │   ├── middlewares/         #   logging (contextvars) + service DI
│   │   ├── texts.py             #   MarkdownV2-safe message builders
│   │   ├── run.py               #   polling (dev) / webhook (prod)
│   │   └── webhook.py
│   ├── domain/                  # framework-free core
│   │   ├── entities.py          #   frozen dataclasses
│   │   ├── enums.py             #   FlightCategory · SummarySource
│   │   └── rules.py             #   FAA flight-category classifier
│   ├── infrastructure/
│   │   ├── db/                  #   Base · models · repositories
│   │   └── external/            #   weather + Gemini clients,
│   │                            #   METAR/TAF parsers, full decoder
│   ├── services/                # weather · taf · llm · airport · user · favorites
│   ├── utils/                   # formatting · icao · telegram_text · time
│   ├── config.py                # Settings (fail-fast, SecretStr)
│   ├── logging.py               # structlog configuration
│   └── main.py                  # FastAPI app factory (lifespan)
├── docker/                      # Dockerfile · docker-compose.yml · init-test-db.sql
├── docs/                        # full technical specification (core scope)
├── migrations/                  # Alembic (versions/)
├── tests/                       # unit/ + integration/  (239 tests)
├── alembic.ini
├── pyproject.toml               # uv-managed dependencies
└── .env.example
```

---

## ✦ Quick start (Docker)

The fastest path — brings up PostgreSQL, runs the Alembic migration automatically, then launches the API (on `:8000`) and the bot (polling).

**Prerequisites:** Docker Desktop.

```bash
# 1 — clone
git clone https://github.com/dimytoday/aviation-weather-assistant.git
cd aviation-weather-assistant

# 2 — configure environment
cp .env.example .env          # then set TELEGRAM_BOT_TOKEN and LLM_API_KEY

# 3 — build & run the whole stack
docker compose -f docker/docker-compose.yml up -d --build
```

| Service | URL |
|---|---|
| ⚙️ API | http://localhost:8000 |
| 📖 Swagger docs | http://localhost:8000/docs |
| ❤️ Health | http://localhost:8000/health |
| 🤖 Bot | your bot in Telegram (polling) |

> The **API runs without a bot token**. The **bot** needs a real token from [@BotFather](https://t.me/BotFather), and summaries need an [`LLM_API_KEY`](https://ai.google.dev/) — without it the bot still works, falling back to the deterministic template.

---

## ✦ Local development

Prefer running on the host? You only need a reachable PostgreSQL (the compose `db` service is fine).

```bash
uv sync                                          # install deps (incl. dev group)
cp .env.example .env                             # point DATABASE_URL at your Postgres

uv run alembic upgrade head                      # apply migrations
uv run uvicorn app.main:app --reload             # API → http://localhost:8000
uv run python -m app.bot.run                     # bot (polling)

uv run pytest -W error::DeprecationWarning       # run the test suite (239 tests)
uv run ruff check . && uv run ruff format --check .
```

> ⚠️ Run the bot in **exactly one place** at a time — Telegram returns a `409 Conflict` if two pollers share a token.

### Handy commands

| Command | Purpose |
|---|---|
| `uv run pytest` | Full async test suite |
| `uv run pytest -v` | Verbose |
| `uv run ruff check .` | Lint |
| `uv run ruff format .` | Auto-format |
| `uv run alembic revision --autogenerate -m "msg"` | New migration from model changes |
| `uv run alembic upgrade head` | Apply migrations |

---

## ✦ Environment variables

Configured in the project-root **`.env`** (see [`.env.example`](.env.example)). Secrets are `SecretStr` (masked in logs) and gitignored — never commit real values. `DATABASE_URL`, `TELEGRAM_BOT_TOKEN` and `LLM_API_KEY` have no default, so the app **fails fast** at startup if any is missing.

| Variable | Description | Default |
|---|---|---|
| `ENVIRONMENT` | `development` (polling) · `production` (webhook) | `development` |
| `DEBUG` | Verbose tracebacks — always `false` in prod | `false` |
| `LOG_LEVEL` | Logging level | `INFO` |
| `DATABASE_URL` | Async Postgres DSN (`postgresql+asyncpg://…`) | — *(required)* |
| `DATABASE_POOL_SIZE` | Connection pool size | `5` |
| `TELEGRAM_BOT_TOKEN` | Token from [@BotFather](https://t.me/BotFather) | — *(required)* |
| `TELEGRAM_WEBHOOK_URL` · `_PATH` · `_SECRET` · `_PORT` | Webhook config — **required only when** `ENVIRONMENT=production` | — / — / — / `8080` |
| `LLM_API_KEY` | Google Gemini API key | — *(required)* |
| `LLM_MODEL` | Gemini model | `gemini-2.5-flash` |
| `LLM_TIMEOUT_SECONDS` | Summary timeout before template fallback | `15` |
| `WEATHER_API_BASE_URL` | aviationweather.gov Data API base | `https://aviationweather.gov/api/data` |

> 💡 The **test database** is not configured here — `tests/conftest.py` derives it from `DATABASE_URL` (swapping the name to `aviation_weather_test`) and creates it automatically.

---

## ✦ API reference

All endpoints are served under **`/v1`** (plus an unversioned `/health`). Interactive documentation lives at `/docs` (Swagger) and `/redoc`.

<details open>
<summary><b>Weather</b></summary>

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Liveness probe |
| `GET` | `/v1/weather/{icao}` | Current METAR — decoded fields, flight category, airport identity, full decode |
| `GET` | `/v1/weather/{icao}/taf` | TAF forecast — flight category per period + full decode |
| `GET` | `/v1/weather/{icao}/category` | Flight category only (lightweight) |

</details>

<details open>
<summary><b>Users & favorites</b></summary>

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/v1/users` | Create or update a user (by `telegram_id`) |
| `GET` | `/v1/users/{telegram_id}/favorites` | List saved airports |
| `POST` | `/v1/users/{telegram_id}/favorites` | Add a favorite (ICAO validated) |
| `DELETE` | `/v1/users/{telegram_id}/favorites/{icao}` | Remove a favorite |

</details>

---

## ✦ Data model

Three tables (§7 of the spec): `users` and `favorite_airports` for the bot's per-user state, and a standalone `airport_cache` keyed by ICAO for the shared 10-minute weather cache.

```mermaid
erDiagram
    USERS ||--o{ FAVORITE_AIRPORTS : saves

    USERS {
        int id PK
        bigint telegram_id UK
        string username
        string first_name
        datetime created_at
        datetime updated_at
    }
    FAVORITE_AIRPORTS {
        int id PK
        int user_id FK
        string icao
        datetime created_at
    }
    AIRPORT_CACHE {
        string icao PK
        text raw_metar
        json parsed_metar
        enum flight_category
        text llm_summary
        enum summary_source
        datetime fetched_at
        datetime expires_at
    }
```

**Design notes**

- 🔗 Deleting a user **cascades** to their favorites (`ondelete="CASCADE"` + ORM `delete-orphan`)
- 🕒 Timestamps default in Python (`utcnow`) rather than a DB `server_default`, so migrations carry no dialect-specific artifacts
- 🗃️ `airport_cache.parsed_metar` is a generic `JSON` snapshot of the `DecodedMetar`; `expires_at = fetched_at + 10 min` drives the fresh/stale decision
- 🌐 `airport_cache` is **not** linked to users — it's a global cache, so two users checking `KJFK` share one upstream fetch
- ✂️ TAF is intentionally **not cached** — it never passes through the LLM, so it's fetched and parsed fresh each request

---

## ✦ Flight categories

Classification follows FAA/NWS thresholds — the **more restrictive** of ceiling and visibility governs, and boundary values fall into the lower (worse) category.

| | Category | Ceiling (AGL) | Visibility | Conditions |
|:---:|---|---|---|---|
| 🟢 | **VFR** | `> 3000 ft` | **and** `> 5 sm` | Visual — clear and comfortable |
| 🔵 | **MVFR** | `1000 – 3000 ft` | **or** `3 – 5 sm` | Marginal visual |
| 🔴 | **IFR** | `500 – <1000 ft` | **or** `1 – <3 sm` | Instrument — reduced |
| 🟣 | **LIFR** | `< 500 ft` | **or** `< 1 sm` | Low instrument — poor |

> A missing ceiling means *unlimited* (VFR on the ceiling axis). The classifier is a pure, unit-tested function in [`domain/rules.py`](app/domain/rules.py) — no LLM, no I/O.

---

## ✦ Testing

**239** tests — unit (parsers, decoder, classifier, formatting, LLM fallback, config, logging, bot texts/keyboards/middlewares/wiring) and integration (API, repositories, weather service, bot webhook).

```bash
uv run pytest -W error::DeprecationWarning     # full suite (warnings are errors)
uv run pytest -v                               # verbose
```

Tests run against a **real** `aviation_weather_test` Postgres database that `tests/conftest.py` derives from `DATABASE_URL` and auto-creates. Each test runs inside a savepoint that is rolled back afterwards, so runs are isolated and leave no data behind.

| Suite | Focus |
|---|---|
| `test_metar_parser` · `test_taf_parser` | Deterministic field extraction |
| `test_report_decoder` | Group-by-group plain-English decode (incl. RMK) |
| `test_flight_category_rules` | FAA VFR/MVFR/IFR/LIFR boundaries |
| `test_llm_fallback` | LLM timeout / error → template |
| `test_weather_service` | Cache hit · miss · stale fallback · not-reporting |
| `test_api_weather` · `test_api_users` | Endpoints, status codes, airport metadata |
| `test_bot_*` | Texts (MarkdownV2), keyboards, middlewares, wiring, webhook |
| `test_airport_service` · `test_formatting` · `test_utils` | Supporting logic |

---

## ✦ Project status

- [x] Deterministic METAR/TAF parser + FAA flight-category classifier
- [x] Full group-by-group decode of every report block, including RMK
- [x] Gemini plain-English summaries with a deterministic template fallback
- [x] Telegram bot (aiogram) — menu, favorites, inline actions, polling/webhook
- [x] REST API (FastAPI `/v1`) with Swagger docs
- [x] PostgreSQL cache with 10-minute TTL and stale-data fallback
- [x] Airport identity (name · IATA · country flag) in headers
- [x] Docker Compose (Postgres · migrate · api · bot) · Alembic migrations · 239 tests · Ruff-clean

---

## ✦ Contributing

If you would like to contribute to the project, please fork the repository and submit a pull request. We welcome all improvements and additions.

---

## ✦ Authors

- [@dimytoday](https://github.com/dimytoday)

---

## ✦ License

Released under the **MIT License** — see [`LICENSE`](LICENSE) for the full text.

---

<div align="center">

**Aviation Weather Assistant** — crafted with care by **DIMYTODAY**.

<sub>A backend portfolio project — Telegram bot + REST API. ⚠️ Informational and educational use only — **not** for real flight planning or in-flight decisions.</sub>

</div>
