"""initial schema

Revision ID: 6723c2748b2f
Revises:
Create Date: 2026-07-25 08:41:26.986085
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "6723c2748b2f"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # create_table implicitly emits CREATE TYPE for each enum once (only
    # airport_cache references them).
    op.create_table(
        "airport_cache",
        sa.Column("icao", sa.String(length=4), nullable=False),
        sa.Column("raw_metar", sa.Text(), nullable=False),
        sa.Column("parsed_metar", sa.JSON(), nullable=False),
        sa.Column(
            "flight_category",
            sa.Enum("VFR", "MVFR", "IFR", "LIFR", name="flightcategory"),
            nullable=False,
        ),
        sa.Column("llm_summary", sa.Text(), nullable=True),
        sa.Column(
            "summary_source",
            sa.Enum("llm", "template", name="summarysource"),
            nullable=False,
        ),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("icao", name=op.f("pk_airport_cache")),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("telegram_id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=True),
        sa.Column("first_name", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(op.f("ix_users_telegram_id"), "users", ["telegram_id"], unique=True)
    op.create_table(
        "favorite_airports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("icao", sa.String(length=4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_favorite_airports_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_favorite_airports")),
    )
    op.create_index(
        op.f("ix_favorite_airports_user_id"),
        "favorite_airports",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_favorite_airports_user_id"), table_name="favorite_airports")
    op.drop_table("favorite_airports")
    op.drop_index(op.f("ix_users_telegram_id"), table_name="users")
    op.drop_table("users")
    op.drop_table("airport_cache")
    # drop_table does NOT drop the Postgres enum types — do it explicitly so a
    # re-upgrade does not fail with "type already exists".
    sa.Enum(name="flightcategory").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="summarysource").drop(op.get_bind(), checkfirst=True)
