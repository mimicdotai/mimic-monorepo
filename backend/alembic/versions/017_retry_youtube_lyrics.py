"""Look again for lyrics of YouTube songs that had none

YouTube titles are now matched in more ways (by the song's length, by its original-language
title), so earlier misses are worth one more try.

Revision ID: 017
Revises: 016
Create Date: 2026-12-03

"""

from typing import Sequence, Union

from alembic import op

revision: str = "017"
down_revision: Union[str, Sequence[str], None] = "016"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE track_lyrics
        SET needs_refetch = true
        WHERE spotify_track_id LIKE 'yt.%' AND status IN ('not_found', 'error')
        """
    )


def downgrade() -> None:
    # Asking again does no harm; there is nothing to restore.
    pass
