"""Playlists made in Mimic from the tags a learner picks

Adds track_tags (what kind of song each track is) and playlist_covers (covers people upload).

Revision ID: 025
Revises: 024
Create Date: 2026-12-16

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "025"
down_revision: Union[str, Sequence[str], None] = "024"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "track_tags",
        sa.Column("spotify_track_id", sa.String(length=64), primary_key=True),
        sa.Column("tags", postgresql.JSON(), nullable=False),
        sa.Column("tagged_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "playlist_covers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("content_type", sa.String(length=32), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_playlist_covers_user_id", "playlist_covers", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_playlist_covers_user_id", table_name="playlist_covers")
    op.drop_table("playlist_covers")
    op.drop_table("track_tags")
