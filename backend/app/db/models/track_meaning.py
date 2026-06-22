from __future__ import annotations

from sqlalchemy import String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class TrackMeaning(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "track_meanings"
    __table_args__ = (
        UniqueConstraint(
            "spotify_track_id",
            "language",
            name="uq_track_meanings_spotify_track_id_language",
        ),
    )

    spotify_track_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False)
    track_name: Mapped[str] = mapped_column(String(512), nullable=False)
    artist_name: Mapped[str] = mapped_column(String(512), nullable=False)
    meaning: Mapped[str] = mapped_column(Text, nullable=False)
    model_name: Mapped[str | None] = mapped_column(String(128))
