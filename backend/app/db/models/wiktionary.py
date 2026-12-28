from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class WiktionaryWord(Base):
    """What Wiktionary says of one word in one language, from the Wiktextract edition:
    a JSON list of its parts of speech and their senses (see services/wiktextract.py)."""

    __tablename__ = "wiktionary_words"

    # Wiktionary's code for the language: "es", and "nb", "no", "nn" for Norwegian.
    language: Mapped[str] = mapped_column(String(8), primary_key=True)
    word: Mapped[str] = mapped_column(Text, primary_key=True)
    sections: Mapped[str] = mapped_column(Text, nullable=False)


class WiktionaryImport(Base):
    """Where the loading of one language's file stands."""

    __tablename__ = "wiktionary_imports"

    language: Mapped[str] = mapped_column(String(8), primary_key=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False
    )  # running, done, failed
    words: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # The file's own date, as its server gives it.
    edition: Mapped[str | None] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
