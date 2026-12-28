"""Wiktionary kept on the server: words of the Wiktextract edition, and how loading stands

Revision ID: 037
Revises: 036
Create Date: 2026-12-28

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "037"
down_revision: str | Sequence[str] | None = "036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "wiktionary_words",
        sa.Column("language", sa.String(length=8), nullable=False),
        sa.Column("word", sa.Text(), nullable=False),
        sa.Column("sections", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("language", "word"),
    )
    op.create_table(
        "wiktionary_imports",
        sa.Column("language", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("words", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("edition", sa.String(length=64), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("language"),
    )
    # Lines of a file while it is being loaded: one per part of speech of a word, joined
    # into wiktionary_words at the end. Not logged: it is only ever a working copy.
    op.execute(
        "CREATE UNLOGGED TABLE wiktionary_staging ("
        "language varchar(8) NOT NULL, word text NOT NULL, seq integer NOT NULL, section text NOT NULL)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE wiktionary_staging")
    op.drop_table("wiktionary_imports")
    op.drop_table("wiktionary_words")
