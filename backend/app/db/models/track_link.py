from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TrackLink(Base):
    """The same song on another music service, looked up once and shared by everyone.

    Lets a song stored under its Spotify id (a starter playlist) be played by an account that
    listens on Apple Music.
    """

    __tablename__ = "track_links"

    spotify_track_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    # Apple Music catalogue id of the song; NULL when Apple Music does not have it.
    apple_song_id: Mapped[str | None] = mapped_column(String(32))
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
