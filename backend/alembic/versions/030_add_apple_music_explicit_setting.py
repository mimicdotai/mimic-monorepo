"""Whether an Apple Music account plays songs marked explicit

Apple's sign-in window says so when Apple Music is connected. Without it Apple's player
falls back on a per-country guess and refuses such songs in some countries.

Revision ID: 030
Revises: 029
Create Date: 2026-12-17

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "030"
down_revision: Union[str, Sequence[str], None] = "029"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("apple_music_credentials", sa.Column("explicit_allowed", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("apple_music_credentials", "explicit_allowed")
