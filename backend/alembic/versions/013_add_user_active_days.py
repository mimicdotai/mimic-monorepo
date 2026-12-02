"""Record the days each user opened the app

Revision ID: 013
Revises: 012
Create Date: 2026-12-02

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "013"
down_revision: Union[str, Sequence[str], None] = "012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_active_days",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("day", sa.Date(), primary_key=True),
    )
    # Days with a review certainly were days in the app: count them from the start.
    op.execute(
        """
        INSERT INTO user_active_days (user_id, day)
        SELECT DISTINCT user_id, (reviewed_at AT TIME ZONE 'UTC')::date
        FROM flashcard_reviews
        ON CONFLICT DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_table("user_active_days")
