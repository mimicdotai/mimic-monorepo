from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.db.models.user import User


class Playlist(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "playlists"
    __table_args__ = (UniqueConstraint("user_id", "spotify_id", name="uq_playlists_user_spotify_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
    )
    spotify_id: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    spotify_uri: Mapped[str | None] = mapped_column(String(256))
    public: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    collaborative: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    snapshot_id: Mapped[str | None] = mapped_column(String(128))
    owner_spotify_id: Mapped[str | None] = mapped_column(String(64))
    track_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(2048))
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # For a playlist made in Mimic: the id of its copy on the person's music service, once saved there.
    exported_id: Mapped[str | None] = mapped_column(String(128))

    user: Mapped[User] = relationship(back_populates="playlists")
    tracks: Mapped[list[PlaylistTrack]] = relationship(
        back_populates="playlist",
        cascade="all, delete-orphan",
        order_by="PlaylistTrack.position",
    )


class PlaylistTrack(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "playlist_tracks"
    __table_args__ = (
        UniqueConstraint("playlist_id", "position", name="uq_playlist_tracks_playlist_position"),
    )

    playlist_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("playlists.id", ondelete="CASCADE"),
        index=True,
    )
    spotify_track_id: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    artists: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    album_name: Mapped[str | None] = mapped_column(String(512))
    # Spotify album artwork as sent with the playlist: [{"url", "height", "width"}].
    album_images: Mapped[list[dict] | None] = mapped_column(JSON)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    spotify_uri: Mapped[str | None] = mapped_column(String(256))
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    added_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    playlist: Mapped[Playlist] = relationship(back_populates="tracks")
