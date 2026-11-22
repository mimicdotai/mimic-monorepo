"""Add track_lyric_translations table

Revision ID: 009
Revises: 008
Create Date: 2026-11-22

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "009"
down_revision: Union[str, Sequence[str], None] = "008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "track_lyric_translations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("spotify_track_id", sa.String(length=64), nullable=False),
        sa.Column("target_language", sa.String(length=16), nullable=False),
        sa.Column("lines", postgresql.JSON(astext_type=sa.Text()), nullable=False),
        sa.Column("prompt_version", sa.Integer(), nullable=False),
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
            "target_language",
            name="uq_track_lyric_translations_track_target",
        ),
    )
    op.create_index(
        op.f("ix_track_lyric_translations_spotify_track_id"),
        "track_lyric_translations",
        ["spotify_track_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_track_lyric_translations_spotify_track_id"),
        table_name="track_lyric_translations",
    )
    op.drop_table("track_lyric_translations")
