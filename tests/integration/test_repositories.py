"""Integration tests for the repositories against real PostgreSQL (§10)."""

from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import FlightCategory, SummarySource
from app.infrastructure.db.repositories.cache_repository import CacheRepository
from app.infrastructure.db.repositories.favorites_repository import (
    FavoritesRepository,
)
from app.infrastructure.db.repositories.user_repository import UserRepository
from app.utils.time import utcnow

# ─────────────────────────────── users ──────────────────────────────────────


async def test_get_by_telegram_id_missing_returns_none(session: AsyncSession) -> None:
    assert await UserRepository(session).get_by_telegram_id(999) is None


async def test_get_or_create_creates_then_is_idempotent(
    session: AsyncSession,
) -> None:
    repo = UserRepository(session)
    created = await repo.get_or_create(111, username="alice", first_name="Alice")
    assert created.id is not None

    again = await repo.get_or_create(111)
    assert again.id == created.id  # same row, not a duplicate


async def test_get_or_create_updates_changed_profile_fields(
    session: AsyncSession,
) -> None:
    repo = UserRepository(session)
    await repo.get_or_create(222, username="old", first_name="Old")
    updated = await repo.get_or_create(222, username="new", first_name="New")
    assert updated.username == "new"
    assert updated.first_name == "New"


# ──────────────────────────── favorites ─────────────────────────────────────


async def test_add_favorite_is_idempotent(session: AsyncSession) -> None:
    user = await UserRepository(session).get_or_create(333)
    repo = FavoritesRepository(session)
    first = await repo.add(user.id, "KJFK")
    second = await repo.add(user.id, "KJFK")
    assert first.id == second.id
    assert len(await repo.list_for_user(user.id)) == 1


async def test_list_favorites_ordered_by_created_then_id(
    session: AsyncSession,
) -> None:
    user = await UserRepository(session).get_or_create(444)
    repo = FavoritesRepository(session)
    for icao in ("KJFK", "KLAX", "EGLL"):
        await repo.add(user.id, icao)
    icaos = [f.icao for f in await repo.list_for_user(user.id)]
    assert icaos == ["KJFK", "KLAX", "EGLL"]


async def test_remove_favorite_returns_bool(session: AsyncSession) -> None:
    user = await UserRepository(session).get_or_create(555)
    repo = FavoritesRepository(session)
    await repo.add(user.id, "KJFK")
    assert await repo.remove(user.id, "KJFK") is True
    assert await repo.remove(user.id, "KJFK") is False  # nothing left to remove


async def test_cascade_delete_removes_favorites(session: AsyncSession) -> None:
    user = await UserRepository(session).get_or_create(666)
    fav_repo = FavoritesRepository(session)
    await fav_repo.add(user.id, "KJFK")
    await fav_repo.add(user.id, "KLAX")
    await session.flush()

    # Load the collection so the ORM delete-orphan cascade fires on delete.
    await session.refresh(user, ["favorites"])
    await session.delete(user)
    await session.flush()

    assert await fav_repo.list_for_user(user.id) == []


# ────────────────────────────── cache ───────────────────────────────────────


def _upsert_kwargs(icao: str, *, expires_in_minutes: int) -> dict:
    now = utcnow()
    return {
        "icao": icao,
        "raw_metar": f"{icao} 251200Z 27010KT 10SM CLR 24/17 A3000",
        "parsed_metar": {"wind_speed_kt": 10, "visibility_sm": 10.0},
        "flight_category": FlightCategory.VFR,
        "llm_summary": "Clear and calm.",
        "summary_source": SummarySource.LLM,
        "fetched_at": now,
        "expires_at": now + timedelta(minutes=expires_in_minutes),
    }


async def test_cache_upsert_insert_then_update(session: AsyncSession) -> None:
    repo = CacheRepository(session)
    await repo.upsert(**_upsert_kwargs("KJFK", expires_in_minutes=10))

    updated = await repo.upsert(
        icao="KJFK",
        raw_metar="KJFK 251300Z 00000KT 1/2SM FG VV002 20/19 A2990",
        parsed_metar={"visibility_sm": 0.5},
        flight_category=FlightCategory.LIFR,
        llm_summary=None,
        summary_source=SummarySource.TEMPLATE,
        fetched_at=utcnow(),
        expires_at=utcnow() + timedelta(minutes=10),
    )
    assert updated.flight_category is FlightCategory.LIFR
    assert updated.summary_source is SummarySource.TEMPLATE
    assert updated.llm_summary is None
    # still a single row
    assert await repo.get_any("KJFK") is updated


async def test_get_fresh_returns_row_within_ttl(session: AsyncSession) -> None:
    repo = CacheRepository(session)
    await repo.upsert(**_upsert_kwargs("KLAX", expires_in_minutes=10))
    fresh = await repo.get_fresh("KLAX")
    assert fresh is not None
    assert fresh.flight_category is FlightCategory.VFR


async def test_get_fresh_returns_none_when_expired(session: AsyncSession) -> None:
    repo = CacheRepository(session)
    # expires_in_minutes=-1 → already expired
    await repo.upsert(**_upsert_kwargs("EGLL", expires_in_minutes=-1))
    assert await repo.get_fresh("EGLL") is None
    # but get_any still returns the stale row (§2.12 fallback)
    stale = await repo.get_any("EGLL")
    assert stale is not None
    assert stale.icao == "EGLL"


async def test_get_any_missing_returns_none(session: AsyncSession) -> None:
    assert await CacheRepository(session).get_any("ZZZZ") is None


async def test_enum_persisted_as_value_not_member_name(session: AsyncSession) -> None:
    repo = CacheRepository(session)
    await repo.upsert(**_upsert_kwargs("KDEN", expires_in_minutes=10))
    await session.flush()
    # Read the raw stored strings to prove .value ("VFR"/"llm") is stored.
    result = await session.execute(
        text(
            "SELECT flight_category, summary_source "
            "FROM airport_cache WHERE icao = 'KDEN'"
        )
    )
    category, source = result.one()
    assert category == "VFR"
    assert source == "llm"
