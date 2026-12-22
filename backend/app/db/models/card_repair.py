from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CardRepair(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A saved card that a repair has looked at, and what the repair changed on it.

    A row is written for every card looked at, changed or not: that is how a repair knows a
    card is done and never asks the dictionary about it again. Where the card was changed,
    what it said before is kept, so a change can be read back and undone.
    """

    __tablename__ = "card_repairs"
    __table_args__ = (UniqueConstraint("flashcard_id", "repair", name="uq_card_repairs_card_repair"),)

    # Gone with the card, and with the account the card belongs to.
    flashcard_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("flashcards.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Which repair looked at it ("dictionary-answer").
    repair: Mapped[str] = mapped_column(String(32), nullable=False)
    changed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False)
    word: Mapped[str] = mapped_column(String(512), nullable=False)
    # Only where the card was changed.
    old_meaning: Mapped[str | None] = mapped_column(Text)
    new_meaning: Mapped[str | None] = mapped_column(Text)
    old_notes: Mapped[str | None] = mapped_column(Text)
    new_notes: Mapped[str | None] = mapped_column(Text)
