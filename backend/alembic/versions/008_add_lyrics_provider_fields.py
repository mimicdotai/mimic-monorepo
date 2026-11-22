"""Add provider-neutral lyrics fields to track_lyrics

Revision ID: 008
Revises: 007
Create Date: 2026-11-21

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "008"
down_revision: Union[str, Sequence[str], None] = "007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("track_lyrics", "musixmatch_track_id", new_column_name="provider_track_id")

    # Every row that exists before this migration was written by the Musixmatch code path.
    op.add_column(
        "track_lyrics",
        sa.Column("lyrics_provider", sa.String(length=32), server_default="musixmatch", nullable=False),
    )
    # No default from here on: new rows must say which provider they came from.
    op.alter_column("track_lyrics", "lyrics_provider", server_default=None)

    op.add_column("track_lyrics", sa.Column("synced_lyrics", sa.Text(), nullable=True))
    op.add_column(
        "track_lyrics",
        sa.Column("needs_refetch", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )

    # Musixmatch's free tier ended every excerpt with a notice and a tracking number.
    op.execute(
        r"""
        UPDATE track_lyrics
        SET lyrics_body = regexp_replace(
            lyrics_body,
            '\s*\*+ This Lyrics is NOT for Commercial use \*+.*$',
            ''
        )
        WHERE lyrics_body LIKE '%This Lyrics is NOT for Commercial use%'
        """
    )

    # Ask the new provider once about every cached row, except lyrics already known to be
    # in a language nobody can study. The list is the study languages on the day of this
    # migration (ja, it, fr, ne, no) plus the two other ISO 639-1 codes for Norwegian.
    op.execute(
        """
        UPDATE track_lyrics
        SET needs_refetch = true
        WHERE status <> 'found'
           OR lyrics_language IS NULL
           OR lower(btrim(lyrics_language)) IN ('', 'ja', 'it', 'fr', 'ne', 'no', 'nb', 'nn')
        """
    )


def downgrade() -> None:
    # An id from another provider must not end up in a column named musixmatch_track_id.
    op.execute("UPDATE track_lyrics SET provider_track_id = NULL WHERE lyrics_provider <> 'musixmatch'")

    op.drop_column("track_lyrics", "needs_refetch")
    op.drop_column("track_lyrics", "synced_lyrics")
    op.drop_column("track_lyrics", "lyrics_provider")
    op.alter_column("track_lyrics", "provider_track_id", new_column_name="musixmatch_track_id")
