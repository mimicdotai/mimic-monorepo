"""How well each card is remembered: stability and difficulty

Revision ID: 036
Revises: 035
Create Date: 2026-12-28

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "036"
down_revision: Union[str, Sequence[str], None] = "035"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("flashcards", sa.Column("stability", sa.Float(), nullable=True))
    op.add_column("flashcards", sa.Column("difficulty", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("flashcards", "difficulty")
    op.drop_column("flashcards", "stability")
