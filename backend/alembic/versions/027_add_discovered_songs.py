"""Songs Mimic found on the music services' charts, to build playlists from

Revision ID: 027
Revises: 026
Create Date: 2026-12-17

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "027"
down_revision: Union[str, Sequence[str], None] = "026"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "discovered_songs",
        sa.Column("spotify_track_id", sa.String(length=64), primary_key=True),
        sa.Column("service", sa.String(length=16), nullable=False),
        sa.Column("language", sa.String(length=8), nullable=False),
        sa.Column("name", sa.String(length=512), nullable=False),
        sa.Column("artists", postgresql.JSON(), nullable=False),
        sa.Column("album_name", sa.String(length=512), nullable=True),
        sa.Column("album_images", postgresql.JSON(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("spotify_uri", sa.String(length=256), nullable=True),
        sa.Column("discovered_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_discovered_songs_service_language", "discovered_songs", ["service", "language"])
    op.create_table(
        "discovery_runs",
        sa.Column("service", sa.String(length=16), primary_key=True),
        sa.Column("language", sa.String(length=8), primary_key=True),
        sa.Column("ran_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("found", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_table("discovery_runs")
    op.drop_index("ix_discovered_songs_service_language", table_name="discovered_songs")
    op.drop_table("discovered_songs")
