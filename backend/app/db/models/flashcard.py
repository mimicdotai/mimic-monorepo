from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.db.models.flashcard_review import FlashcardReview
    from app.db.models.user import User


class Flashcard(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "flashcards"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
    )
    spotify_track_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    # The user's own deck this card is in; None for the built-in deck of its type.
    deck_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("flashcard_decks.id", ondelete="SET NULL"), index=True
    )
    selection_type: Mapped[str] = mapped_column(String(16), nullable=False)
    front_word: Mapped[str] = mapped_column(String(512), nullable=False)
    reading: Mapped[str | None] = mapped_column(String(512))
    meaning: Mapped[str] = mapped_column(Text, nullable=False)
    example_lyric: Mapped[str] = mapped_column(Text, nullable=False)
    example_translation: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(16), nullable=False)
    is_suspended: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reps_completed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reps_total: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    track_name: Mapped[str | None] = mapped_column(String(512))
    artist_name: Mapped[str | None] = mapped_column(String(512))
    lyric_snippet_start_ms: Mapped[int | None] = mapped_column(Integer)
    lyric_snippet_label: Mapped[str | None] = mapped_column(String(32))
    audio_word_url: Mapped[str | None] = mapped_column(String(2048))
    audio_example_url: Mapped[str | None] = mapped_column(String(2048))
    audio_snippet_url: Mapped[str | None] = mapped_column(String(2048))

    srs_state: Mapped[str] = mapped_column(String(16), default="new", nullable=False, index=True)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    interval_seconds: Mapped[int | None] = mapped_column(Integer)
    interval_days: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    ease_factor: Mapped[float] = mapped_column(Float, default=2.5, nullable=False)
    # How well the card is remembered (see services/fsrs.py). Empty until its first answer
    # under that model.
    stability: Mapped[float | None] = mapped_column(Float)
    difficulty: Mapped[float | None] = mapped_column(Float)
    review_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lapse_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_rating: Mapped[str | None] = mapped_column(String(16))

    user: Mapped[User] = relationship(back_populates="flashcards")
    reviews: Mapped[list[FlashcardReview]] = relationship(
        back_populates="flashcard",
        cascade="all, delete-orphan",
    )
