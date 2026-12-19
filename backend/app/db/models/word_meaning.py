from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class WordMeaning(Base):
    """What one word of one language means in English, asked of the AI model once and kept.

    For words whose dictionary entry is missing or says nothing useful (a conjugated Korean
    verb such as 있어). Shared by every user's dictionary list.
    """

    __tablename__ = "word_meanings"

    language: Mapped[str] = mapped_column(String(8), primary_key=True)
    word: Mapped[str] = mapped_column(String(96), primary_key=True)
    # The dictionary form (있다 for 있어); NULL when the word is its own dictionary form.
    base: Mapped[str | None] = mapped_column(String(96))
    meaning: Mapped[str] = mapped_column(String(200), nullable=False)
    # "noun", "verb", "adjective", "adverb", "pronoun", "function"; NULL when not given.
    kind: Mapped[str | None] = mapped_column(String(16))
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
