from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.db.models.user import User


class GoogleCredential(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Google tokens that let Mimic read one person's YouTube playlists. Stored encrypted."""

    __tablename__ = "google_credentials"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    access_token: Mapped[str] = mapped_column(Text, nullable=False)
    refresh_token: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # What the person allowed on Google's consent screen, space separated. NULL for sign-ins
    # from before this was kept, which could only read.
    scopes: Mapped[str | None] = mapped_column(Text)

    user: Mapped[User] = relationship(back_populates="google_credentials")
