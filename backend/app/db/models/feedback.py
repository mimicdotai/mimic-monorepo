from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDPrimaryKeyMixin


class Feedback(Base, UUIDPrimaryKeyMixin):
    """Something a user told us: in-app feedback, or their reason for deleting the account."""

    __tablename__ = "feedback"

    # Deliberately not a foreign key: the note outlives a deleted account.
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    source: Mapped[str] = mapped_column(String(32), nullable=False)  # "feedback" | "account_deleted"
    category: Mapped[str | None] = mapped_column(String(64))
    rating: Mapped[str | None] = mapped_column(String(16))
    message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
