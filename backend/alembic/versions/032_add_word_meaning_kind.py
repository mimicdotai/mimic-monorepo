"""The word class the AI model gave with a word's meaning

Revision ID: 032
Revises: 031
Create Date: 2026-12-19

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "032"
down_revision: Union[str, Sequence[str], None] = "031"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("word_meanings", sa.Column("kind", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("word_meanings", "kind")
