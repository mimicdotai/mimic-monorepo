"""Remember the word class of words in lyrics

Revision ID: 020
Revises: 019
Create Date: 2026-12-05

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "020"
down_revision: Union[str, Sequence[str], None] = "019"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "word_types",
        sa.Column("language", sa.String(8), primary_key=True),
        sa.Column("word", sa.String(96), primary_key=True),
        sa.Column("kind", sa.String(16), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("word_types")
