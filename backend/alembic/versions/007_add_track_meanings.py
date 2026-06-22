"""Add track_meanings table

Revision ID: 007
Revises: 006
Create Date: 2026-06-13

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "007"
down_revision: Union[str, Sequence[str], None] = "006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "track_meanings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("spotify_track_id", sa.String(length=64), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=False),
        sa.Column("track_name", sa.String(length=512), nullable=False),
        sa.Column("artist_name", sa.String(length=512), nullable=False),
        sa.Column("meaning", sa.Text(), nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "spotify_track_id",
            "language",
            name="uq_track_meanings_spotify_track_id_language",
        ),
    )
    op.create_index(
        op.f("ix_track_meanings_spotify_track_id"),
        "track_meanings",
        ["spotify_track_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_track_meanings_spotify_track_id"), table_name="track_meanings")
    op.drop_table("track_meanings")
