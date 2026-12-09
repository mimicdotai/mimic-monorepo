"""Look Russian and Ukrainian words without a class up again

Participles are now classed as verbs, and a word Wiktionary has no page for gets its class
from its ending. Words stored without a class are forgotten so they are asked again.

Revision ID: 022
Revises: 021
Create Date: 2026-12-09

"""

from typing import Sequence, Union

from alembic import op

revision: str = "022"
down_revision: Union[str, Sequence[str], None] = "021"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DELETE FROM word_types WHERE kind IS NULL AND language IN ('ru', 'uk')")


def downgrade() -> None:
    # The words are simply looked up again; there is nothing to restore.
    pass
