import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.data.supported_languages import validate_language_code
from app.db.models import TrackLyrics, TrackMeaning
from app.services.openai_client import OpenAIError, generate_track_meaning_text

logger = logging.getLogger(__name__)


class TrackMeaningConfigError(Exception):
    pass


def ensure_openai_configured() -> None:
    if not get_settings().lyrics_may_be_translated:
        raise TrackMeaningConfigError("Song meanings are turned off")
    if not get_settings().openai_compatible_key:
        raise TrackMeaningConfigError("OpenAI is not configured")


async def _load_lyrics(session: AsyncSession, spotify_track_id: str) -> TrackLyrics:
    result = await session.execute(
        select(TrackLyrics).where(
            TrackLyrics.spotify_track_id == spotify_track_id,
            TrackLyrics.status == "found",
        )
    )
    lyrics = result.scalar_one_or_none()
    if lyrics is None or not lyrics.lyrics_body:
        raise LookupError("Track lyrics not found")
    return lyrics


async def _get_stored_meaning(
    session: AsyncSession,
    *,
    spotify_track_id: str,
    language: str,
) -> TrackMeaning | None:
    result = await session.execute(
        select(TrackMeaning).where(
            TrackMeaning.spotify_track_id == spotify_track_id,
            TrackMeaning.language == language,
        )
    )
    return result.scalar_one_or_none()


async def get_or_generate_track_meaning(
    session: AsyncSession,
    *,
    spotify_track_id: str,
    language: str,
) -> tuple[TrackMeaning, bool]:
    """Return stored meaning and whether it was served from cache."""
    language = validate_language_code(language)
    ensure_openai_configured()

    cached = await _get_stored_meaning(
        session,
        spotify_track_id=spotify_track_id,
        language=language,
    )
    if cached is not None:
        logger.info("Serving cached track meaning for %s (language=%s)", spotify_track_id, language)
        return cached, True

    lyrics = await _load_lyrics(session, spotify_track_id)
    settings = get_settings()

    meaning_text = await generate_track_meaning_text(
        track_name=lyrics.track_name,
        artist_name=lyrics.artist_name,
        lyrics_body=lyrics.lyrics_body,
        lyrics_language=None if lyrics.lyrics_language == "und" else lyrics.lyrics_language,
        target_language=language,
    )

    row = TrackMeaning(
        spotify_track_id=spotify_track_id,
        language=language,
        track_name=lyrics.track_name,
        artist_name=lyrics.artist_name,
        meaning=meaning_text,
        model_name=settings.model_name,
    )
    session.add(row)
    try:
        await session.commit()
        await session.refresh(row)
        logger.info("Stored new track meaning for %s (language=%s)", spotify_track_id, language)
        return row, False
    except IntegrityError:
        await session.rollback()
        cached = await _get_stored_meaning(
            session,
            spotify_track_id=spotify_track_id,
            language=language,
        )
        if cached is None:
            raise
        logger.info(
            "Track meaning for %s (language=%s) was created concurrently; serving cached row",
            spotify_track_id,
            language,
        )
        return cached, True
