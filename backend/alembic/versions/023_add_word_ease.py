"""Rate each lyric word by how easy it is to look up

Adds word_types.ease: "clear", "several" or "unknown". Words stored before this have no
rating; they are rated the next time a song that uses them is opened.

Revision ID: 023
Revises: 022
Create Date: 2026-12-15

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "023"
down_revision: Union[str, Sequence[str], None] = "022"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("word_types", sa.Column("ease", sa.String(length=8), nullable=True))


def downgrade() -> None:
    op.drop_column("word_types", "ease")
