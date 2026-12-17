"""Why the last look at a music service's charts came back empty

Revision ID: 028
Revises: 027
Create Date: 2026-12-17

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "028"
down_revision: Union[str, Sequence[str], None] = "027"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("discovery_runs", sa.Column("note", sa.String(length=200), nullable=True))


def downgrade() -> None:
    op.drop_column("discovery_runs", "note")
