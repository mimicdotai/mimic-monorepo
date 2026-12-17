from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.db.models.user import User


class AppleMusicCredential(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """The Music User Token that lets Mimic read one person's Apple Music library."""

    __tablename__ = "apple_music_credentials"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    # Stored encrypted, like the Spotify tokens.
    music_user_token: Mapped[str] = mapped_column(Text, nullable=False)
    # The Apple Music storefront (country), e.g. "us"; used to build links to songs.
    storefront: Mapped[str | None] = mapped_column(String(8))
    # Whether the account plays songs marked explicit, as Apple said when it was connected.
    # NULL when Apple did not say (or the account was connected before this was kept).
    explicit_allowed: Mapped[bool | None] = mapped_column(Boolean)

    user: Mapped[User] = relationship(back_populates="apple_music_credentials")
