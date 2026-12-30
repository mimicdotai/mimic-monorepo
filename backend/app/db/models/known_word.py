from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class KnownWord(Base):
    """A word the learner says they know already, without a card for it."""

    __tablename__ = "known_words"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    language: Mapped[str] = mapped_column(String(16), primary_key=True)
    # The word as it was sung, lower-cased and without punctuation around it.
    word: Mapped[str] = mapped_column(String(128), primary_key=True)
    # Its dictionary form where the lyrics give one (Japanese): the word is then known in any form.
    base_form: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
