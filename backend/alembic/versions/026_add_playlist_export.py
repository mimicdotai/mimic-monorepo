"""Saving a playlist made in Mimic to the learner's own music service

Adds playlists.exported_id (the copy's id on the music service) and google_credentials.scopes
(what the person allowed on Google's consent screen).

Revision ID: 026
Revises: 025
Create Date: 2026-12-17

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "026"
down_revision: Union[str, Sequence[str], None] = "025"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("playlists", sa.Column("exported_id", sa.String(length=128), nullable=True))
    op.add_column("google_credentials", sa.Column("scopes", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("google_credentials", "scopes")
    op.drop_column("playlists", "exported_id")
