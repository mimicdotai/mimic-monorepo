"""Reports from learners that a card is wrong

Revision ID: 034
Revises: 033
Create Date: 2026-12-21

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "034"
down_revision: Union[str, Sequence[str], None] = "033"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "card_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("flashcard_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("language", sa.String(length=16), nullable=False),
        sa.Column("selection_type", sa.String(length=16), nullable=False, server_default="word"),
        sa.Column("word", sa.String(length=512), nullable=False),
        sa.Column("reading", sa.String(length=512), nullable=True),
        sa.Column("meaning", sa.Text(), nullable=False, server_default=""),
        sa.Column("example_lyric", sa.Text(), nullable=False, server_default=""),
        sa.Column("example_translation", sa.Text(), nullable=False, server_default=""),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("spotify_track_id", sa.String(length=64), nullable=True),
        sa.Column("track_name", sa.String(length=512), nullable=True),
        sa.Column("artist_name", sa.String(length=512), nullable=True),
        sa.Column("problems", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("comment", sa.Text(), nullable=False, server_default=""),
        sa.Column("corrected_meaning", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=16), nullable=False, server_default="card"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_card_reports_user_id", "card_reports", ["user_id"])
    op.create_index("ix_card_reports_flashcard_id", "card_reports", ["flashcard_id"])
    op.create_index("ix_card_reports_status", "card_reports", ["status"])


def downgrade() -> None:
    op.drop_index("ix_card_reports_status", table_name="card_reports")
    op.drop_index("ix_card_reports_flashcard_id", table_name="card_reports")
    op.drop_index("ix_card_reports_user_id", table_name="card_reports")
    op.drop_table("card_reports")
