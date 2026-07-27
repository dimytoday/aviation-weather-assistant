"""SQLAlchemy async engine, session factory, and declarative Base.

The engine is bound to ``settings.database_url``; tests use their OWN engine in
``conftest.py`` (§10) — its URL derived from ``database_url`` — never this one.

``type_annotation_map`` registers the two domain enums so a column can be
declared as ``Mapped[FlightCategory]`` without repeating ``Enum(...)`` each
time (§3). ``values_callable`` makes SQLAlchemy persist the enum ``.value``
(``"VFR"`` / ``"template"``) rather than the Python member name.
"""

from collections.abc import AsyncIterator

from sqlalchemy import Enum as SAEnum
from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import settings
from app.domain.enums import FlightCategory, SummarySource

# Stable constraint names so Alembic autogenerate diffs stay free of spurious
# constraint-rename noise.
_NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def _enum(python_enum: type) -> SAEnum:
    return SAEnum(python_enum, values_callable=lambda e: [m.value for m in e])


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=_NAMING_CONVENTION)
    type_annotation_map = {
        FlightCategory: _enum(FlightCategory),
        SummarySource: _enum(SummarySource),
    }


def _create_engine():
    url = settings.database_url.get_secret_value()
    # pool_size is only valid for the real DB pool; harmless to always pass for
    # postgresql, but guard so a future non-pooled URL would not choke.
    if url.startswith("postgresql"):
        return create_async_engine(url, pool_size=settings.database_pool_size)
    return create_async_engine(url)


engine = _create_engine()
async_session_factory = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: yield a session, commit on clean exit.

    If the request handler raises, the exception propagates through the
    ``yield`` before the commit line runs and the context manager rolls back.
    """
    async with async_session_factory() as session:
        yield session
        await session.commit()
