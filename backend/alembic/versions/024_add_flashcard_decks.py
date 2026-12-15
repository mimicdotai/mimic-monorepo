"""Let users make their own flashcard decks

Adds flashcard_decks and flashcards.deck_id. A card without a deck is in the built-in
deck of its type, so nothing changes for existing cards.

Revision ID: 024
Revises: 023
Create Date: 2026-12-15

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "024"
down_revision: Union[str, Sequence[str], None] = "023"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "flashcard_decks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("language", sa.String(length=16), nullable=False),
        sa.Column("selection_type", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_flashcard_decks_user_id", "flashcard_decks", ["user_id"])
    op.add_column(
        "flashcards",
        sa.Column(
            "deck_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("flashcard_decks.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_flashcards_deck_id", "flashcards", ["deck_id"])


def downgrade() -> None:
    op.drop_index("ix_flashcards_deck_id", table_name="flashcards")
    op.drop_column("flashcards", "deck_id")
    op.drop_index("ix_flashcard_decks_user_id", table_name="flashcard_decks")
    op.drop_table("flashcard_decks")
