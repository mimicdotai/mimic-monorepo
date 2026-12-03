"""Accounts that sign in with Apple and read Apple Music

Revision ID: 015
Revises: 014
Create Date: 2026-12-03

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "015"
down_revision: Union[str, Sequence[str], None] = "014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column("users", "spotify_id", existing_type=sa.String(64), nullable=True)
    op.add_column("users", sa.Column("apple_id", sa.String(128), nullable=True))
    op.create_index("ix_users_apple_id", "users", ["apple_id"], unique=True)
    op.create_table(
        "apple_music_credentials",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("music_user_token", sa.Text(), nullable=False),
        sa.Column("storefront", sa.String(8), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index(
        "ix_apple_music_credentials_user_id", "apple_music_credentials", ["user_id"], unique=True
    )


def downgrade() -> None:
    op.drop_index("ix_apple_music_credentials_user_id", table_name="apple_music_credentials")
    op.drop_table("apple_music_credentials")
    op.drop_index("ix_users_apple_id", table_name="users")
    op.drop_column("users", "apple_id")
    # Accounts without a Spotify id cannot exist once the column is required again.
    op.execute("DELETE FROM users WHERE spotify_id IS NULL")
    op.alter_column("users", "spotify_id", existing_type=sa.String(64), nullable=False)
