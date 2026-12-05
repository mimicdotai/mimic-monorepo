import logging
import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import and_, delete, func, or_, select, true
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Playlist, PlaylistTrack, TrackLyrics, TrackMeaning
from app.db.session import async_session_factory
from app.services.lrclib_api import (
    FetchedLyrics,
    LrclibError,
    LrclibTransientError,
    create_lrclib_client,
    fetch_track_lyrics,
)

logger = logging.getLogger(__name__)

# Once stored with one of these statuses, a track is not looked up again unless needs_refetch is set.
# "removed" is a song whose lyrics were taken down at a rights holder's request: it is never
# looked up again and nothing replaces it.
FINAL_LYRICS_STATUSES = frozenset({"found", "not_found", "instrumental", "error", "removed"})
# A new answer only replaces a stored one that is not more informative.
STATUS_RANK = {"error": 0, "not_found": 1, "instrumental": 2, "found": 3, "removed": 4}
# Stop a sync after this many provider failures in a row: the provider is down, not the tracks.
MAX_CONSECUTIVE_TRANSIENT_FAILURES = 3

PendingTrack = tuple[str, str, list[str], int | None]


def _primary_artist(artists: list[str]) -> str:
    return artists[0] if artists else "Unknown Artist"


def _canonical_language(code: str | None) -> str:
    normalized = (code or "").strip().lower()
    return {"nb": "no", "nn": "no"}.get(normalized, normalized)


def _should_replace(existing: TrackLyrics, fetched: FetchedLyrics) -> bool:
    if STATUS_RANK.get(fetched.status, 0) < STATUS_RANK.get(existing.status, 0):
        return False  # never trade lyrics for a miss
    crossing_providers = existing.lyrics_provider != fetched.provider
    if crossing_providers and existing.status == "found" and fetched.status == "found":
        old_language = _canonical_language(existing.lyrics_language)
        if old_language and fetched.lyrics_language != old_language:
            return False  # probably a different recording or a romanised copy
        if len(fetched.lyrics_body or "") < len(existing.lyrics_body or ""):
            return False
    return True


async def _apply_fetched_lyrics(
    session: AsyncSession,
    *,
    spotify_track_id: str,
    track_name: str,
    artist_name: str,
    fetched: FetchedLyrics,
    synced_at: datetime,
) -> str:
    """Merge one provider answer into track_lyrics. Returns the row's status afterwards."""
    from app.services.lyrics_removal import REMOVED_STATUS, is_removed

    if is_removed(track_name, artist_name):
        # Taken down at a rights holder's request: keep a marker, never the words.
        fetched = FetchedLyrics(status=REMOVED_STATUS)
    result = await session.execute(
        select(TrackLyrics)
        .where(TrackLyrics.spotify_track_id == spotify_track_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    existing = result.scalar_one_or_none()

    if existing is not None and not _should_replace(existing, fetched):
        existing.needs_refetch = False
        await session.flush()
        return existing.status

    if existing is not None and existing.status == "found" and existing.lyrics_body != fetched.lyrics_body:
        # Meanings were written from the old text.
        await session.execute(delete(TrackMeaning).where(TrackMeaning.spotify_track_id == spotify_track_id))

    row = {
        "id": uuid.uuid4(),
        "spotify_track_id": spotify_track_id,
        "track_name": track_name,
        "artist_name": artist_name,
        "lyrics_provider": fetched.provider,
        "provider_track_id": fetched.provider_track_id,
        "lyrics_body": fetched.lyrics_body,
        "synced_lyrics": fetched.synced_lyrics,
        "lyrics_language": fetched.lyrics_language,
        "status": fetched.status,
        "needs_refetch": False,
        "synced_at": synced_at,
    }
    insert_stmt = insert(TrackLyrics).values(**row)
    upsert_stmt = insert_stmt.on_conflict_do_update(
        constraint="uq_track_lyrics_spotify_track_id",
        set_={key: insert_stmt.excluded[key] for key in row if key not in ("id", "spotify_track_id")},
    )
    await session.execute(upsert_stmt)
    return fetched.status


async def _tracks_needing_lyrics(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    playlist_id: uuid.UUID | None = None,
) -> list[PendingTrack]:
    settled_ids = select(TrackLyrics.spotify_track_id).where(
        TrackLyrics.status.in_(FINAL_LYRICS_STATUSES),
        TrackLyrics.needs_refetch.is_(False),
    )

    tracks_result = await session.execute(
        select(
            PlaylistTrack.spotify_track_id,
            PlaylistTrack.name,
            PlaylistTrack.artists,
            PlaylistTrack.duration_ms,
        )
        .join(Playlist, Playlist.id == PlaylistTrack.playlist_id)
        .outerjoin(TrackLyrics, TrackLyrics.spotify_track_id == PlaylistTrack.spotify_track_id)
        .where(Playlist.user_id == user_id)
        .where(
            or_(
                PlaylistTrack.spotify_track_id.not_in(settled_ids),
                # A miss is only final for the name it was looked up under: a song whose
                # title is now read differently (YouTube titles) deserves another look.
                and_(TrackLyrics.status == "not_found", TrackLyrics.track_name != PlaylistTrack.name),
            )
        )
        .where(Playlist.id == playlist_id if playlist_id is not None else true())
        # Never-fetched tracks first, then cached excerpts to upgrade, then old misses.
        .order_by(
            TrackLyrics.id.is_not(None),
            func.coalesce(TrackLyrics.status, "") != "found",
            PlaylistTrack.spotify_track_id,
        )
    )

    pending: list[PendingTrack] = []
    seen: set[str] = set()
    for spotify_track_id, name, artists, duration_ms in tracks_result.all():
        if spotify_track_id in seen:
            continue
        seen.add(spotify_track_id)
        pending.append((spotify_track_id, name, artists or [], duration_ms))
    return pending


async def count_tracks_needing_lyrics(session: AsyncSession, user_id: uuid.UUID) -> int:
    return len(await _tracks_needing_lyrics(session, user_id))


async def sync_user_lyrics(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    max_seconds: float | None = None,
    playlist_id: uuid.UUID | None = None,
) -> dict:
    """Fetch lyrics for the user's tracks that have none cached (all, or one playlist's).

    ``max_seconds`` bounds how long one call may run; tracks not reached stay pending and are
    reported in ``tracks_pending``.
    """
    synced_at = datetime.now(UTC)
    pending_tracks = await _tracks_needing_lyrics(session, user_id, playlist_id=playlist_id)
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

    logger.info("Fetching lyrics for %d tracks (user %s)", len(pending_tracks), user_id)

    lyrics_found = 0
    lyrics_missing = 0
    lyrics_failed = 0
    consecutive_failures = 0
    started = time.monotonic()

    async with create_lrclib_client() as client:
        for index, (spotify_track_id, track_name, artists, duration_ms) in enumerate(pending_tracks, start=1):
            if max_seconds is not None and time.monotonic() - started > max_seconds:
                logger.info("Lyrics sync time budget reached for user %s — the rest stays pending", user_id)
                break

            artist_name = _primary_artist(artists)
            logger.info(
                "Fetching lyrics %d/%d: %s — %s",
                index,
                len(pending_tracks),
                track_name,
                artist_name,
            )

            try:
                fetched = await fetch_track_lyrics(
                    client,
                    track_name=track_name,
                    artists=artists,
                    duration_ms=duration_ms,
                    # YouTube and Apple Music show some songs under a romanised or
                    # translated title ("Nozomi" for 望み), not the name lyrics are filed under.
                    match_by_length=spotify_track_id.startswith(("yt.", "am.")),
                )
            except LrclibTransientError as exc:
                # Nothing is stored, so the track is tried again on the next sync.
                logger.warning("LRCLIB unavailable for %s — %s: %s", track_name, artist_name, exc.message)
                lyrics_failed += 1
                consecutive_failures += 1
                if exc.status_code == 429 or consecutive_failures >= MAX_CONSECUTIVE_TRANSIENT_FAILURES:
                    logger.warning("Stopping lyrics sync for user %s: LRCLIB is not answering", user_id)
                    break
                continue
            except LrclibError as exc:
                logger.error("LRCLIB rejected %s — %s: %s", track_name, artist_name, exc.message)
                fetched = FetchedLyrics(status="error")

            consecutive_failures = 0
            status_after = await _apply_fetched_lyrics(
                session,
                spotify_track_id=spotify_track_id,
                track_name=track_name,
                artist_name=artist_name,
                fetched=fetched,
                synced_at=synced_at,
            )
            await session.commit()

            if status_after == "found":
                lyrics_found += 1
            else:
                lyrics_missing += 1

    result = {
        "tracks_processed": lyrics_found + lyrics_missing,
        "lyrics_found": lyrics_found,
        "lyrics_missing": lyrics_missing,
        "lyrics_failed": lyrics_failed,
        "tracks_pending": len(pending_tracks) - lyrics_found - lyrics_missing,
        "synced_at": synced_at.isoformat(),
    }
    logger.info("Lyrics sync complete for user %s: %s", user_id, result)
    return result


async def sync_user_lyrics_task(user_id: uuid.UUID) -> None:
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


# Playlists whose lyrics are being fetched right now, so opening one twice starts one fetch.
_playlists_in_progress: set[uuid.UUID] = set()
PLAYLIST_LYRICS_BUDGET_SECONDS = 120.0


async def sync_playlist_lyrics_task(user_id: uuid.UUID, playlist_id: uuid.UUID) -> None:
    """Fetch lyrics for one playlist ahead of the rest: the one the person is looking at."""
    if playlist_id in _playlists_in_progress:
        return
    _playlists_in_progress.add(playlist_id)
    try:
        async with async_session_factory() as session:
            await sync_user_lyrics(
                session,
                user_id,
                max_seconds=PLAYLIST_LYRICS_BUDGET_SECONDS,
                playlist_id=playlist_id,
            )
    except Exception:
        logger.exception("Lyrics fetch for playlist %s failed", playlist_id)
    finally:
        _playlists_in_progress.discard(playlist_id)


async def playlist_tracks_without_lyrics(
    session: AsyncSession,
    playlist_id: uuid.UUID,
    *,
    language: str | None,
    limit: int = 30,
) -> tuple[list[dict], int]:
    """A playlist's songs that cannot be shown for a study language, and why.

    Returns the songs (name, artists, reason) and how many of them are still waiting for
    their lyrics to be looked up. Reasons: "pending", "not_found", "instrumental",
    "other_language".
    """
    rows = await session.execute(
        select(
            PlaylistTrack.name,
            PlaylistTrack.artists,
            TrackLyrics.status,
            TrackLyrics.lyrics_language,
            TrackLyrics.track_name,
            TrackLyrics.needs_refetch,
        )
        .outerjoin(TrackLyrics, TrackLyrics.spotify_track_id == PlaylistTrack.spotify_track_id)
        .where(PlaylistTrack.playlist_id == playlist_id)
        .order_by(PlaylistTrack.position)
    )
    missing: list[dict] = []
    pending = 0
    wanted = (language or "").lower()
    for name, artists, status, lyrics_language, looked_up_as, needs_refetch in rows.all():
        if status == "found":
            if not wanted or (lyrics_language or "").lower() == wanted:
                continue
            reason = "other_language"
        elif status is None or needs_refetch or (status == "not_found" and looked_up_as != name):
            reason = "pending"
            pending += 1
        elif status == "instrumental":
            reason = "instrumental"
        else:
            reason = "not_found"
        if len(missing) < limit:
            missing.append({"name": name, "artists": list(artists or []), "reason": reason})
    return missing, pending
