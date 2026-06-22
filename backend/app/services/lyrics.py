import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import Playlist, PlaylistTrack, TrackLyrics
from app.db.session import async_session_factory
from app.services.musixmatch_api import MusixmatchApiError, get_track_lyrics, search_track

logger = logging.getLogger(__name__)

# Once stored with one of these statuses, we never call Musixmatch again for that track.
FINAL_LYRICS_STATUSES = frozenset({"found", "not_found", "instrumental", "error"})


def _primary_artist(artists: list[str]) -> str:
    return artists[0] if artists else "Unknown Artist"


async def _fetch_lyrics_for_track(track_name: str, artist_name: str) -> dict:
    musixmatch_track = await search_track(track_name, artist_name)
    if musixmatch_track is None:
        return {
            "musixmatch_track_id": None,
            "lyrics_body": None,
            "lyrics_language": None,
            "status": "not_found",
        }

    musixmatch_track_id = int(musixmatch_track["track_id"])
    lyrics = await get_track_lyrics(musixmatch_track_id)
    if lyrics is None:
        return {
            "musixmatch_track_id": musixmatch_track_id,
            "lyrics_body": None,
            "lyrics_language": None,
            "status": "not_found",
        }

    lyrics_body = (lyrics.get("lyrics_body") or "").strip()
    if not lyrics_body or lyrics_body.lower() == "instrumental":
        return {
            "musixmatch_track_id": musixmatch_track_id,
            "lyrics_body": lyrics_body or None,
            "lyrics_language": lyrics.get("lyrics_language"),
            "status": "instrumental" if lyrics_body.lower() == "instrumental" else "not_found",
        }

    return {
        "musixmatch_track_id": musixmatch_track_id,
        "lyrics_body": lyrics_body,
        "lyrics_language": lyrics.get("lyrics_language"),
        "status": "found",
    }


async def _upsert_track_lyrics(
    session: AsyncSession,
    *,
    spotify_track_id: str,
    track_name: str,
    artist_name: str,
    lyrics_data: dict,
    synced_at: datetime,
) -> None:
    row = {
        "id": uuid.uuid4(),
        "spotify_track_id": spotify_track_id,
        "track_name": track_name,
        "artist_name": artist_name,
        "musixmatch_track_id": lyrics_data["musixmatch_track_id"],
        "lyrics_body": lyrics_data["lyrics_body"],
        "lyrics_language": lyrics_data["lyrics_language"],
        "status": lyrics_data["status"],
        "synced_at": synced_at,
    }
    insert_stmt = insert(TrackLyrics).values(**row)
    upsert_stmt = insert_stmt.on_conflict_do_update(
        constraint="uq_track_lyrics_spotify_track_id",
        set_={
            "track_name": insert_stmt.excluded.track_name,
            "artist_name": insert_stmt.excluded.artist_name,
            "musixmatch_track_id": insert_stmt.excluded.musixmatch_track_id,
            "lyrics_body": insert_stmt.excluded.lyrics_body,
            "lyrics_language": insert_stmt.excluded.lyrics_language,
            "status": insert_stmt.excluded.status,
            "synced_at": insert_stmt.excluded.synced_at,
        },
    )
    await session.execute(upsert_stmt)


async def _tracks_needing_lyrics(session: AsyncSession, user_id: uuid.UUID) -> list[tuple[str, str, list[str]]]:
    cached_ids = select(TrackLyrics.spotify_track_id).where(
        TrackLyrics.status.in_(FINAL_LYRICS_STATUSES)
    )

    tracks_result = await session.execute(
        select(PlaylistTrack.spotify_track_id, PlaylistTrack.name, PlaylistTrack.artists)
        .join(Playlist, Playlist.id == PlaylistTrack.playlist_id)
        .where(Playlist.user_id == user_id)
        .where(PlaylistTrack.spotify_track_id.not_in(cached_ids))
    )

    pending: list[tuple[str, str, list[str]]] = []
    seen: set[str] = set()
    for spotify_track_id, name, artists in tracks_result.all():
        if spotify_track_id in seen:
            continue
        seen.add(spotify_track_id)
        pending.append((spotify_track_id, name, artists))
    return pending


async def count_tracks_needing_lyrics(session: AsyncSession, user_id: uuid.UUID) -> int:
    return len(await _tracks_needing_lyrics(session, user_id))


async def sync_user_lyrics(session: AsyncSession, user_id: uuid.UUID) -> dict:
    if not get_settings().musixmatch_api_key:
        raise ValueError("MUSIXMATCH_API_KEY is not configured")

    synced_at = datetime.now(UTC)
    pending_tracks = await _tracks_needing_lyrics(session, user_id)
    if not pending_tracks:
        logger.info("All playlist tracks already have cached lyrics for user %s — skipping", user_id)
        return {
            "tracks_processed": 0,
            "lyrics_found": 0,
            "lyrics_missing": 0,
            "lyrics_failed": 0,
            "tracks_pending": 0,
            "synced_at": synced_at.isoformat(),
        }

    logger.info("Fetching lyrics for %d new tracks (user %s)", len(pending_tracks), user_id)

    lyrics_found = 0
    lyrics_missing = 0
    lyrics_failed = 0

    for index, (spotify_track_id, track_name, artists) in enumerate(pending_tracks, start=1):
        artist_name = _primary_artist(artists)
        logger.info(
            "Fetching lyrics %d/%d: %s — %s",
            index,
            len(pending_tracks),
            track_name,
            artist_name,
        )

        try:
            lyrics_data = await _fetch_lyrics_for_track(track_name, artist_name)
        except MusixmatchApiError as exc:
            logger.error(
                "Musixmatch error for %s — %s: %s",
                track_name,
                artist_name,
                exc.message,
            )
            lyrics_failed += 1
            if exc.status_code != 403:
                await _upsert_track_lyrics(
                    session,
                    spotify_track_id=spotify_track_id,
                    track_name=track_name,
                    artist_name=artist_name,
                    lyrics_data={
                        "musixmatch_track_id": None,
                        "lyrics_body": None,
                        "lyrics_language": None,
                        "status": "error",
                    },
                    synced_at=synced_at,
                )
                await session.commit()
            if exc.status_code == 403:
                break
            continue

        await _upsert_track_lyrics(
            session,
            spotify_track_id=spotify_track_id,
            track_name=track_name,
            artist_name=artist_name,
            lyrics_data=lyrics_data,
            synced_at=synced_at,
        )
        await session.commit()

        if lyrics_data["status"] == "found":
            lyrics_found += 1
        else:
            lyrics_missing += 1

    result = {
        "tracks_processed": lyrics_found + lyrics_missing,
        "lyrics_found": lyrics_found,
        "lyrics_missing": lyrics_missing,
        "lyrics_failed": lyrics_failed,
        "tracks_pending": len(pending_tracks) - lyrics_found - lyrics_missing - lyrics_failed,
        "synced_at": synced_at.isoformat(),
    }
    logger.info("Lyrics sync complete for user %s: %s", user_id, result)
    return result


async def sync_user_lyrics_task(user_id: uuid.UUID) -> None:
    if not get_settings().musixmatch_api_key:
        logger.warning("Skipping lyrics sync for user %s: MUSIXMATCH_API_KEY not set", user_id)
        return

    logger.info("Background lyrics sync started for user %s", user_id)
    async with async_session_factory() as session:
        try:
            pending = await count_tracks_needing_lyrics(session, user_id)
            if not pending:
                logger.info(
                    "All tracks already have cached lyrics for user %s — skipping lyrics sync",
                    user_id,
                )
                return
            await sync_user_lyrics(session, user_id)
        except Exception:
            logger.exception("Background lyrics sync failed for user %s", user_id)
            await session.rollback()
            raise
    logger.info("Background lyrics sync finished for user %s", user_id)
