"""Look again for lyrics of Apple Music songs that had none

Apple Music songs are now also matched by the artist and the song's length, so earlier
misses under a romanised title are worth one more try.

Revision ID: 018
Revises: 017
Create Date: 2026-12-03

"""

from typing import Sequence, Union

from alembic import op

revision: str = "018"
down_revision: Union[str, Sequence[str], None] = "017"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE track_lyrics
        SET needs_refetch = true
        WHERE spotify_track_id LIKE 'am.%' AND status IN ('not_found', 'error')
        """
    )


def downgrade() -> None:
    # Asking again does no harm; there is nothing to restore.
    pass
