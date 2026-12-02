"""Cut existing flashcard meanings to their first sense

Dictionary meanings were stored as several senses joined with "; ", which made cards too long
to read at a glance. New cards keep only the first sense; this does the same for saved ones.

Revision ID: 014
Revises: 013
Create Date: 2026-12-02

"""

from typing import Sequence, Union

from alembic import op

revision: str = "014"
down_revision: Union[str, Sequence[str], None] = "013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE flashcards
        SET meaning = btrim(split_part(meaning, '; ', 1))
        WHERE selection_type = 'word'
          AND position('; ' in meaning) > 0
          AND btrim(split_part(meaning, '; ', 1)) <> ''
        """
    )


def downgrade() -> None:
    # The dropped senses are not kept.
    pass
