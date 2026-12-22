"""Saved cards a repair has looked at, and what it changed on them

Revision ID: 035
Revises: 034
Create Date: 2026-12-22

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "035"
down_revision: Union[str, Sequence[str], None] = "034"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "card_repairs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("flashcard_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("repair", sa.String(length=32), nullable=False),
        sa.Column("changed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("language", sa.String(length=16), nullable=False),
        sa.Column("word", sa.String(length=512), nullable=False),
        sa.Column("old_meaning", sa.Text(), nullable=True),
        sa.Column("new_meaning", sa.Text(), nullable=True),
        sa.Column("old_notes", sa.Text(), nullable=True),
        sa.Column("new_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["flashcard_id"], ["flashcards.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("flashcard_id", "repair", name="uq_card_repairs_card_repair"),
    )
    op.create_index("ix_card_repairs_flashcard_id", "card_repairs", ["flashcard_id"])
    op.create_index("ix_card_repairs_changed", "card_repairs", ["changed"])


def downgrade() -> None:
    op.drop_index("ix_card_repairs_changed", table_name="card_repairs")
    op.drop_index("ix_card_repairs_flashcard_id", table_name="card_repairs")
    op.drop_table("card_repairs")
