from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class TrackLyrics(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "track_lyrics"
    __table_args__ = (UniqueConstraint("spotify_track_id", name="uq_track_lyrics_spotify_track_id"),)

    spotify_track_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    track_name: Mapped[str] = mapped_column(String(512), nullable=False)
    artist_name: Mapped[str] = mapped_column(String(512), nullable=False)
    musixmatch_track_id: Mapped[int | None] = mapped_column(Integer)
    lyrics_body: Mapped[str | None] = mapped_column(Text)
    lyrics_language: Mapped[str | None] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_found")
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
