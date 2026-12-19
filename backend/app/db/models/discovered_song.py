from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DiscoveredSong(Base):
    """A song found on a music service's charts, not (yet) in anybody's playlist.

    Holds the same fields as a playlist track so it can be copied into a playlist made in Mimic.
    """

    __tablename__ = "discovered_songs"
    __table_args__ = (Index("ix_discovered_songs_service_language", "service", "language"),)

    spotify_track_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    service: Mapped[str] = mapped_column(String(16), nullable=False)
    # The language it was looked for; what it is really sung in is known once lyrics are found.
    language: Mapped[str] = mapped_column(String(8), nullable=False)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    artists: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    album_name: Mapped[str | None] = mapped_column(String(512))
    album_images: Mapped[list[dict] | None] = mapped_column(JSON)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    spotify_uri: Mapped[str | None] = mapped_column(String(256))
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class DiscoveryRun(Base):
    """When the charts of one service were last read for one language."""

    __tablename__ = "discovery_runs"

    service: Mapped[str] = mapped_column(String(16), primary_key=True)
    language: Mapped[str] = mapped_column(String(8), primary_key=True)
    ran_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # What the service answered when nothing could be read, for telling the learner why.
    note: Mapped[str | None] = mapped_column(String(200))


class FollowedArtist(Base):
    """An artist with a song in the language, whose other songs have been looked for."""

    __tablename__ = "followed_artists"

    service: Mapped[str] = mapped_column(String(16), primary_key=True)
    language: Mapped[str] = mapped_column(String(8), primary_key=True)
    artist: Mapped[str] = mapped_column(String(256), primary_key=True)
    found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    searched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AppleSongAvailability(Base):
    """Whether Apple Music has a song for playing in one country (storefront)."""

    __tablename__ = "apple_song_availability"

    storefront: Mapped[str] = mapped_column(String(8), primary_key=True)
    song_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    available: Mapped[bool] = mapped_column(Boolean, nullable=False)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
