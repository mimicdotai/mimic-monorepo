"""Give each flashcard the language of the song it came from

Cards used to take the language the user was studying when the card was made, so a card made
from an Italian song while Japanese was selected landed in the Japanese stack.

Revision ID: 011
Revises: 010
Create Date: 2026-12-01

"""

from typing import Sequence, Union

from alembic import op

revision: str = "011"
down_revision: Union[str, Sequence[str], None] = "010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE flashcards AS card
        SET language = lyrics.lyrics_language
        FROM track_lyrics AS lyrics
        WHERE lyrics.spotify_track_id = card.spotify_track_id
          AND lyrics.lyrics_language IN ('ja', 'it', 'fr', 'ne', 'no')
          AND card.language <> lyrics.lyrics_language
        """
    )


def downgrade() -> None:
    # The previous language of each card is not kept, and the new one is the correct one.
    pass
