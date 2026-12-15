from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class WordType(Base):
    """The word class of one word of one language, looked up once and shared by every song."""

    __tablename__ = "word_types"

    language: Mapped[str] = mapped_column(String(8), primary_key=True)
    # The word as it is keyed in lyrics: lower-cased, without punctuation around it.
    word: Mapped[str] = mapped_column(String(96), primary_key=True)
    # "noun", "verb", "adjective", "adverb", "pronoun", "function"; NULL when unknown.
    kind: Mapped[str | None] = mapped_column(String(16))
    # How easy the word is to look up: "clear" (one plain entry), "several" (more than one
    # word class or many meanings), "unknown" (no dictionary entry); NULL when not yet rated.
    ease: Mapped[str | None] = mapped_column(String(8))
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
