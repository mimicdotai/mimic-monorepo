"""Add flashcard SRS fields and review log

Revision ID: 006
Revises: 005
Create Date: 2026-06-13

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "006"
down_revision: Union[str, Sequence[str], None] = "005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "flashcards",
        sa.Column("srs_state", sa.String(length=16), server_default="new", nullable=False),
    )
    op.add_column(
        "flashcards",
        sa.Column("due_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.add_column(
        "flashcards",
        sa.Column("interval_seconds", sa.Integer(), nullable=True),
    )
    op.add_column(
        "flashcards",
        sa.Column("interval_days", sa.Float(), server_default="0", nullable=False),
    )
    op.add_column(
        "flashcards",
        sa.Column("ease_factor", sa.Float(), server_default="2.5", nullable=False),
    )
    op.add_column(
        "flashcards",
        sa.Column("review_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "flashcards",
        sa.Column("lapse_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("flashcards", sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("flashcards", sa.Column("last_rating", sa.String(length=16), nullable=True))

    op.create_index(op.f("ix_flashcards_due_at"), "flashcards", ["due_at"], unique=False)
    op.create_index(op.f("ix_flashcards_srs_state"), "flashcards", ["srs_state"], unique=False)

    op.create_table(
        "flashcard_reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("flashcard_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rating", sa.String(length=16), nullable=False),
        sa.Column("srs_state_before", sa.String(length=16), nullable=False),
        sa.Column("srs_state_after", sa.String(length=16), nullable=False),
        sa.Column("due_at_after", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "reviewed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["flashcard_id"], ["flashcards.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_flashcard_reviews_flashcard_id"),
        "flashcard_reviews",
        ["flashcard_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_flashcard_reviews_user_id"),
        "flashcard_reviews",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_flashcard_reviews_reviewed_at"),
        "flashcard_reviews",
        ["reviewed_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_flashcard_reviews_reviewed_at"), table_name="flashcard_reviews")
    op.drop_index(op.f("ix_flashcard_reviews_user_id"), table_name="flashcard_reviews")
    op.drop_index(op.f("ix_flashcard_reviews_flashcard_id"), table_name="flashcard_reviews")
    op.drop_table("flashcard_reviews")
    op.drop_index(op.f("ix_flashcards_srs_state"), table_name="flashcards")
    op.drop_index(op.f("ix_flashcards_due_at"), table_name="flashcards")
    op.drop_column("flashcards", "last_rating")
    op.drop_column("flashcards", "last_reviewed_at")
    op.drop_column("flashcards", "lapse_count")
    op.drop_column("flashcards", "review_count")
    op.drop_column("flashcards", "ease_factor")
    op.drop_column("flashcards", "interval_days")
    op.drop_column("flashcards", "interval_seconds")
    op.drop_column("flashcards", "due_at")
    op.drop_column("flashcards", "srs_state")
