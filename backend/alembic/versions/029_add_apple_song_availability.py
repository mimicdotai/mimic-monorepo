"""Which Apple Music songs can be played in which country

A song found on one country's charts is not always on Apple Music in the learner's own
country.

Revision ID: 029
Revises: 028
Create Date: 2026-12-17

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "029"
down_revision: Union[str, Sequence[str], None] = "028"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "apple_song_availability",
        sa.Column("storefront", sa.String(length=8), primary_key=True),
        sa.Column("song_id", sa.String(length=32), primary_key=True),
        sa.Column("available", sa.Boolean(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("apple_song_availability")
