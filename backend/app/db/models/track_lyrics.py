from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class TrackLyrics(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "track_lyrics"
    __table_args__ = (UniqueConstraint("spotify_track_id", name="uq_track_lyrics_spotify_track_id"),)

    spotify_track_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    track_name: Mapped[str] = mapped_column(String(512), nullable=False)
    artist_name: Mapped[str] = mapped_column(String(512), nullable=False)
    # Who supplied this row: "lrclib", or "musixmatch" for rows cached before migration 008.
    lyrics_provider: Mapped[str] = mapped_column(String(32), nullable=False)
    # That provider's own id for the matched record (meaningless without lyrics_provider).
    provider_track_id: Mapped[int | None] = mapped_column(Integer)
    lyrics_body: Mapped[str | None] = mapped_column(Text)
    # Raw LRC text ("[mm:ss.xx] line") from the provider. Deferred: load it with undefer().
    synced_lyrics: Mapped[str | None] = mapped_column(Text, deferred=True)
    # Lowercase ISO 639-1 code, "und" when lyrics exist but detection was not confident,
    # NULL when there are no lyrics.
    lyrics_language: Mapped[str | None] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_found")
    # True = ask the provider again on the next sync even though status is final.
    needs_refetch: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
