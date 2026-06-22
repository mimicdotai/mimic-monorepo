"""Add track_lyrics table

Revision ID: 003
Revises: 002
Create Date: 2026-06-13

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "003"
down_revision: Union[str, Sequence[str], None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "track_lyrics",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("spotify_track_id", sa.String(length=64), nullable=False),
        sa.Column("track_name", sa.String(length=512), nullable=False),
        sa.Column("artist_name", sa.String(length=512), nullable=False),
        sa.Column("musixmatch_track_id", sa.Integer(), nullable=True),
        sa.Column("lyrics_body", sa.Text(), nullable=True),
        sa.Column("lyrics_language", sa.String(length=16), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.UniqueConstraint("spotify_track_id", name="uq_track_lyrics_spotify_track_id"),
    )
    op.create_index(
        op.f("ix_track_lyrics_spotify_track_id"),
        "track_lyrics",
        ["spotify_track_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_track_lyrics_spotify_track_id"), table_name="track_lyrics")
    op.drop_table("track_lyrics")
