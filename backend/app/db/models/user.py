from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.db.models.apple_music_credential import AppleMusicCredential
    from app.db.models.flashcard import Flashcard
    from app.db.models.google_credential import GoogleCredential
    from app.db.models.playlist import Playlist
    from app.db.models.spotify_credential import SpotifyCredential


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "users"

    # Exactly one of these identifies the account: Spotify, Sign in with Apple, or Google.
    spotify_id: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    apple_id: Mapped[str | None] = mapped_column(String(128), unique=True, index=True)
    google_id: Mapped[str | None] = mapped_column(String(128), unique=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(256))
    email: Mapped[str | None] = mapped_column(String(320))
    spotify_uri: Mapped[str | None] = mapped_column(String(128))
    country: Mapped[str | None] = mapped_column(String(2))
    product: Mapped[str | None] = mapped_column(String(32))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    preferred_language: Mapped[str | None] = mapped_column(String(16))
    flashcard_settings: Mapped[dict | None] = mapped_column(JSON)

    spotify_credentials: Mapped[SpotifyCredential | None] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    apple_music_credentials: Mapped[AppleMusicCredential | None] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    google_credentials: Mapped[GoogleCredential | None] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    playlists: Mapped[list[Playlist]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    flashcards: Mapped[list[Flashcard]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )

    @property
    def music_service(self) -> str:
        """Which music service the account signs in with."""
        if self.spotify_id:
            return "spotify"
        return "youtube_music" if self.google_id else "apple_music"
