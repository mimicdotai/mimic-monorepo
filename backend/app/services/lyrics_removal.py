"""Honouring take-down requests for lyrics: nothing is stored or shown for removed songs."""

import logging

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.data.removed_lyrics import REMOVED_LYRICS
from app.db.models import TrackLyrics, TrackLyricTranslation, TrackMeaning
from app.services.lrclib_api import _fold, clean_track_title

logger = logging.getLogger(__name__)

REMOVED_STATUS = "removed"


def is_removed(track_name: str | None, artist_name: str | None, entries: list[dict[str, str]] | None = None) -> bool:
    """Whether a song's lyrics were taken down. ``entries`` defaults to the stored list."""
    artist = _fold(artist_name)
    title = _fold(clean_track_title(track_name or ""))
    for entry in REMOVED_LYRICS if entries is None else entries:
        wanted_artist = _fold(entry.get("artist"))
        if not wanted_artist or wanted_artist != artist:
            continue
        wanted_title = entry.get("title")
        if not wanted_title or _fold(clean_track_title(wanted_title)) == title:
            return True
    return False


async def clear_removed_lyrics(session: AsyncSession, entries: list[dict[str, str]] | None = None) -> int:
    """Clear stored lyrics, translations and meanings of removed songs. Returns how many songs."""
    wanted = REMOVED_LYRICS if entries is None else entries
    if not wanted:
        return 0
    rows = await session.execute(
        select(TrackLyrics).where(TrackLyrics.status != REMOVED_STATUS, TrackLyrics.lyrics_body.is_not(None))
    )
    cleared = 0
    for lyrics in rows.scalars().all():
        if not is_removed(lyrics.track_name, lyrics.artist_name, wanted):
            continue
        track_id = lyrics.spotify_track_id
        lyrics.status = REMOVED_STATUS
        lyrics.lyrics_body = None
        lyrics.synced_lyrics = None
        lyrics.lyrics_language = None
        lyrics.needs_refetch = False
        await session.execute(delete(TrackLyricTranslation).where(TrackLyricTranslation.spotify_track_id == track_id))
        await session.execute(delete(TrackMeaning).where(TrackMeaning.spotify_track_id == track_id))
        cleared += 1
    await session.commit()
    if cleared:
        logger.info("Cleared stored lyrics of %d removed songs", cleared)
    return cleared
