from __future__ import annotations

import uuid

from sqlalchemy import String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CardReport(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A learner's word that a card is wrong: the card as they saw it, and what they said."""

    __tablename__ = "card_reports"

    # Deliberately not foreign keys: a report outlives the card, and the account it came from
    # (it is unlinked from the account when that is deleted).
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    flashcard_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False)
    selection_type: Mapped[str] = mapped_column(String(16), nullable=False, default="word")
    word: Mapped[str] = mapped_column(String(512), nullable=False)
    reading: Mapped[str | None] = mapped_column(String(512))
    meaning: Mapped[str] = mapped_column(Text, nullable=False, default="")
    example_lyric: Mapped[str] = mapped_column(Text, nullable=False, default="")
    example_translation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    notes: Mapped[str | None] = mapped_column(Text)
    spotify_track_id: Mapped[str | None] = mapped_column(String(64))
    track_name: Mapped[str | None] = mapped_column(String(512))
    artist_name: Mapped[str | None] = mapped_column(String(512))
    # What the learner ticked, comma-separated: meaning, reading, translation, note, word, other.
    problems: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    comment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # The meaning the learner had typed in its place when they sent the report, if they had.
    corrected_meaning: Mapped[str | None] = mapped_column(Text)
    # Where in the app it was shown: "review", "card" (a saved card), "draft" (a card not saved
    # yet) or "dictionary" (the word's page in the dictionary).
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="card")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open", index=True)  # "open" | "done"
