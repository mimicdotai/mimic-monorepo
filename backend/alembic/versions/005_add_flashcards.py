"""Add flashcards table

Revision ID: 005
Revises: 004
Create Date: 2026-06-13

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "005"
down_revision: Union[str, Sequence[str], None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "flashcards",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("spotify_track_id", sa.String(length=64), nullable=False),
        sa.Column("selection_type", sa.String(length=16), nullable=False),
        sa.Column("front_word", sa.String(length=512), nullable=False),
        sa.Column("reading", sa.String(length=512), nullable=True),
        sa.Column("meaning", sa.Text(), nullable=False),
        sa.Column("example_lyric", sa.Text(), nullable=False),
        sa.Column("example_translation", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("language", sa.String(length=16), nullable=False),
        sa.Column("is_suspended", sa.Boolean(), nullable=False),
        sa.Column("reps_completed", sa.Integer(), nullable=False),
        sa.Column("reps_total", sa.Integer(), nullable=False),
        sa.Column("track_name", sa.String(length=512), nullable=True),
        sa.Column("artist_name", sa.String(length=512), nullable=True),
        sa.Column("lyric_snippet_start_ms", sa.Integer(), nullable=True),
        sa.Column("lyric_snippet_label", sa.String(length=32), nullable=True),
        sa.Column("audio_word_url", sa.String(length=2048), nullable=True),
        sa.Column("audio_example_url", sa.String(length=2048), nullable=True),
        sa.Column("audio_snippet_url", sa.String(length=2048), nullable=True),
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_flashcards_user_id"), "flashcards", ["user_id"], unique=False)
    op.create_index(
        op.f("ix_flashcards_spotify_track_id"),
        "flashcards",
        ["spotify_track_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_flashcards_spotify_track_id"), table_name="flashcards")
    op.drop_index(op.f("ix_flashcards_user_id"), table_name="flashcards")
    op.drop_table("flashcards")
