from __future__ import annotations

from sqlalchemy import Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class TrackLyricTranslation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "track_lyric_translations"
    __table_args__ = (
        UniqueConstraint(
            "spotify_track_id",
            "target_language",
            name="uq_track_lyric_translations_track_target",
        ),
    )

    spotify_track_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target_language: Mapped[str] = mapped_column(String(16), nullable=False)
    # [{"source": "<lyric line>", "translation": "<text>" | null}], unique lines in order of appearance.
    lines: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    # Bump PROMPT_VERSION in services/lyric_translation.py to regenerate stored translations.
    prompt_version: Mapped[int] = mapped_column(Integer, nullable=False)
    model_name: Mapped[str | None] = mapped_column(String(128))
