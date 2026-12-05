"""Look linking words up again under the corrected rule

Words stored as linking words include adverbs that can also join clauses ("ya"). They are
forgotten here so the next song that uses them asks again.

Revision ID: 021
Revises: 020
Create Date: 2026-12-05

"""

from typing import Sequence, Union

from alembic import op

revision: str = "021"
down_revision: Union[str, Sequence[str], None] = "020"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DELETE FROM word_types WHERE kind = 'function'")


def downgrade() -> None:
    # The words are simply looked up again; there is nothing to restore.
    pass
