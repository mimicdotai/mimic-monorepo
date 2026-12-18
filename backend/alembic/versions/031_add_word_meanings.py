"""Word meanings asked of the AI model, kept so each word is asked once

Revision ID: 031
Revises: 030
Create Date: 2026-12-18

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "031"
down_revision: Union[str, Sequence[str], None] = "030"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "word_meanings",
        sa.Column("language", sa.String(length=8), nullable=False),
        sa.Column("word", sa.String(length=96), nullable=False),
        sa.Column("base", sa.String(length=96), nullable=True),
        sa.Column("meaning", sa.String(length=200), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("language", "word"),
    )


def downgrade() -> None:
    op.drop_table("word_meanings")
