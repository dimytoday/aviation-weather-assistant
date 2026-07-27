"""ORM models — the three CORE tables (§7).

The "how it is stored" model of the three from §3. Timestamps use a Python-side
``default=utcnow`` (not ``server_default``) so the generated migration carries
no dialect-specific ``CURRENT_TIMESTAMP`` artifacts. JSON columns use the
generic ``sqlalchemy.JSON`` (not ``JSONB``), per §7.
"""

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.domain.enums import FlightCategory, SummarySource
from app.infrastructure.db.base import Base
from app.utils.time import utcnow


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    username: Mapped[str | None] = mapped_column(String(64))
    first_name: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    favorites: Mapped[list["FavoriteAirport"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class FavoriteAirport(Base):
    __tablename__ = "favorite_airports"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    icao: Mapped[str] = mapped_column(String(4))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )

    user: Mapped["User"] = relationship(back_populates="favorites")


class AirportCache(Base):
    __tablename__ = "airport_cache"

    icao: Mapped[str] = mapped_column(String(4), primary_key=True)
    raw_metar: Mapped[str] = mapped_column(Text)
    parsed_metar: Mapped[dict] = mapped_column(JSON)
    flight_category: Mapped[FlightCategory]  # SAEnum via type_annotation_map
    llm_summary: Mapped[str | None] = mapped_column(Text)
    summary_source: Mapped[SummarySource] = mapped_column(
        default=SummarySource.TEMPLATE
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
