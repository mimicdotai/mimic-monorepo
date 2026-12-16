from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, LargeBinary, String, func
from sqlalchemy.dialects.postgresql import JSON, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDPrimaryKeyMixin


class TrackTags(Base):
    """What kind of song a track is (style, mood, era), worked out once and shared by everyone.

    Used to build a playlist from the tags a learner picks.
    """

    __tablename__ = "track_tags"

    spotify_track_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    # Tag names from playlist_generator.TAG_GROUPS; an empty list when nothing fitted.
    tags: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    tagged_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PlaylistCover(Base, UUIDPrimaryKeyMixin):
    """A picture a person uploaded as the cover of a playlist made in Mimic."""

    __tablename__ = "playlist_covers"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
    )
    content_type: Mapped[str] = mapped_column(String(32), nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
