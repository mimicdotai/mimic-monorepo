"""Accounts that sign in with Google and read YouTube Music playlists

Revision ID: 016
Revises: 015
Create Date: 2026-12-03

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "016"
down_revision: Union[str, Sequence[str], None] = "015"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("google_id", sa.String(128), nullable=True))
    op.create_index("ix_users_google_id", "users", ["google_id"], unique=True)
    op.create_table(
        "google_credentials",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("access_token", sa.Text(), nullable=False),
        sa.Column("refresh_token", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_google_credentials_user_id", "google_credentials", ["user_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_google_credentials_user_id", table_name="google_credentials")
    op.drop_table("google_credentials")
    # Accounts that only have a Google identity cannot sign in once it is gone.
    op.execute("DELETE FROM users WHERE google_id IS NOT NULL AND spotify_id IS NULL AND apple_id IS NULL")
    op.drop_index("ix_users_google_id", table_name="users")
    op.drop_column("users", "google_id")
