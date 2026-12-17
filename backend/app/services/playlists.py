import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Playlist, PlaylistTrack, SpotifyCredential, User
from app.db.session import async_session_factory
from app.services.playlist_items import extract_track_from_item
from app.services.spotify_api import (
    SpotifyApiError,
    build_user_playlists_with_liked_songs,
    fetch_playlist_track_items,
)
from app.services.lyrics import count_tracks_needing_lyrics, sync_user_lyrics_task
from app.services.spotify_scopes import ensure_playlist_scopes, has_library_read_scope
from app.services.spotify_tokens import get_valid_spotify_access_token

logger = logging.getLogger(__name__)


def _parse_added_at(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _playlist_image_url(playlist_data: dict) -> str | None:
    images = playlist_data.get("images") or []
    if not images:
        return None
    return images[0].get("url")


def _dedupe_spotify_playlists(playlists: list[dict]) -> list[dict]:
    deduped: dict[str, dict] = {}
    for playlist in playlists:
        deduped[playlist["id"]] = playlist
    return list(deduped.values())


def _playlist_row(user_id: uuid.UUID, playlist_data: dict, *, synced_at: datetime) -> dict:
    owner = playlist_data.get("owner") or {}
    return {
        "id": uuid.uuid4(),
        "user_id": user_id,
        "spotify_id": playlist_data["id"],
        "name": playlist_data.get("name") or "Untitled playlist",
        "description": playlist_data.get("description"),
        "spotify_uri": playlist_data.get("uri"),
        "public": bool(playlist_data.get("public")),
        "collaborative": bool(playlist_data.get("collaborative")),
        "snapshot_id": playlist_data.get("snapshot_id"),
        "owner_spotify_id": owner.get("id"),
        "track_count": playlist_data.get("tracks", {}).get("total", 0),
        "image_url": _playlist_image_url(playlist_data),
        "synced_at": synced_at,
    }


def _album_images(album: dict) -> list[dict] | None:
    images = [
        {"url": image["url"], "height": image.get("height"), "width": image.get("width")}
        for image in album.get("images") or []
        if isinstance(image, dict) and image.get("url")
    ]
    return images or None


def _map_track(playlist_id: uuid.UUID, item: dict, position: int) -> PlaylistTrack | None:
    track = extract_track_from_item(item)
    if track is None:
        return None

    artists = [artist["name"] for artist in track.get("artists", []) if artist.get("name")]
    album = track.get("album") or {}

    return PlaylistTrack(
        playlist_id=playlist_id,
        spotify_track_id=track["id"],
        name=track.get("name") or "Unknown track",
        artists=artists,
        album_name=album.get("name"),
        album_images=_album_images(album),
        duration_ms=track.get("duration_ms"),
        spotify_uri=track.get("uri"),
        position=position,
        added_at=_parse_added_at(item.get("added_at")),
    )


async def _load_granted_scopes(session: AsyncSession, user_id: uuid.UUID) -> str:
    result = await session.execute(
        select(SpotifyCredential.scopes).where(SpotifyCredential.user_id == user_id)
    )
    scopes = result.scalar_one_or_none()
    if scopes is None:
        raise ValueError("Spotify account is not connected")
    return scopes


async def _upsert_playlist(
    session: AsyncSession,
    user_id: uuid.UUID,
    playlist_data: dict,
    *,
    synced_at: datetime,
) -> Playlist:
    row = _playlist_row(user_id, playlist_data, synced_at=synced_at)
    insert_stmt = insert(Playlist).values(**row)
    upsert_stmt = (
        insert_stmt.on_conflict_do_update(
            constraint="uq_playlists_user_spotify_id",
            set_={
                "name": insert_stmt.excluded.name,
                "description": insert_stmt.excluded.description,
                "spotify_uri": insert_stmt.excluded.spotify_uri,
                "public": insert_stmt.excluded.public,
                "collaborative": insert_stmt.excluded.collaborative,
                "snapshot_id": insert_stmt.excluded.snapshot_id,
                "owner_spotify_id": insert_stmt.excluded.owner_spotify_id,
                "track_count": insert_stmt.excluded.track_count,
                "image_url": insert_stmt.excluded.image_url,
                "synced_at": insert_stmt.excluded.synced_at,
            },
        )
        .returning(Playlist)
    )
    result = await session.execute(upsert_stmt)
    return result.scalar_one()


_COPIED_TRACK_FIELDS = (
    "spotify_track_id",
    "name",
    "artists",
    "album_name",
    "album_images",
    "duration_ms",
    "spotify_uri",
    "position",
    "added_at",
)


async def _borrow_playlist_tracks(session: AsyncSession, playlist: Playlist, playlist_data: dict) -> int | None:
    """Fill a playlist Spotify would not list, from its owner or from another user's synced copy.

    Returns the number of tracks stored, or None when there was nowhere to get them from.
    """
    owner_spotify_id = (playlist_data.get("owner") or {}).get("id") or playlist.owner_spotify_id

    # The owner may list their own playlist; if they use Mimic, ask Spotify with their login.
    if owner_spotify_id:
        owner_id = await session.scalar(select(User.id).where(User.spotify_id == owner_spotify_id))
        if owner_id is not None and owner_id != playlist.user_id:
            try:
                owner_token = await get_valid_spotify_access_token(session, owner_id)
                items = await fetch_playlist_track_items(owner_token, playlist_data)
            except (ValueError, SpotifyApiError) as exc:
                logger.warning("Could not read playlist %s as its owner: %s", playlist.spotify_id, exc)
            else:
                await session.execute(delete(PlaylistTrack).where(PlaylistTrack.playlist_id == playlist.id))
                position = 0
                for item in items:
                    track = _map_track(playlist.id, item, position)
                    if track is not None:
                        session.add(track)
                        position += 1
                if position:
                    playlist.track_count = position
                    return position
                # Spotify listed nothing even for the owner: fall back to a stored copy.

    # Otherwise copy what the most complete synced copy of the same playlist holds.
    source_id = await session.scalar(
        select(Playlist.id)
        .where(
            Playlist.spotify_id == playlist.spotify_id,
            Playlist.id != playlist.id,
            Playlist.track_count > 0,
        )
        .order_by(Playlist.track_count.desc(), Playlist.synced_at.desc())
        .limit(1)
    )
    if source_id is None:
        return None
    source_tracks = (
        (
            await session.execute(
                select(PlaylistTrack).where(PlaylistTrack.playlist_id == source_id).order_by(PlaylistTrack.position)
            )
        )
        .scalars()
        .all()
    )
    await session.execute(delete(PlaylistTrack).where(PlaylistTrack.playlist_id == playlist.id))
    for source in source_tracks:
        session.add(
            PlaylistTrack(
                playlist_id=playlist.id,
                **{field: getattr(source, field) for field in _COPIED_TRACK_FIELDS},
            )
        )
    playlist.track_count = len(source_tracks)
    return len(source_tracks)


async def sync_user_playlists(session: AsyncSession, user_id: uuid.UUID) -> dict:
    logger.info("Starting playlist sync for user %s", user_id)
    spotify_connected = await session.scalar(
        select(SpotifyCredential.id).where(SpotifyCredential.user_id == user_id)
    )
    if spotify_connected is None:
        # An account without Spotify: its music comes from Apple Music or YouTube Music.
        from app.services.apple_music import has_apple_music, sync_apple_music_playlists

        if await has_apple_music(session, user_id):
            return await sync_apple_music_playlists(session, user_id)
        from app.services.youtube_music import has_youtube_music, sync_youtube_music_playlists

        if await has_youtube_music(session, user_id):
            return await sync_youtube_music_playlists(session, user_id)
        return {
            "playlists_synced": 0,
            "tracks_synced": 0,
            "playlists_removed": 0,
            "playlists_skipped": 0,
            "skipped_playlists": [],
            "synced_at": datetime.now(UTC).isoformat(),
        }
    granted_scopes = await _load_granted_scopes(session, user_id)
    ensure_playlist_scopes(granted_scopes)
    access_token = await get_valid_spotify_access_token(session, user_id)
    synced_at = datetime.now(UTC)

    spotify_playlists = _dedupe_spotify_playlists(
        await build_user_playlists_with_liked_songs(
            access_token,
            include_liked_songs=has_library_read_scope(granted_scopes),
        )
    )
    logger.info("Fetched %d playlists from Spotify for user %s", len(spotify_playlists), user_id)
    # A copy of a playlist made in Mimic is already shown as that playlist.
    exported_rows = await session.execute(
        select(Playlist.exported_id).where(Playlist.user_id == user_id, Playlist.exported_id.is_not(None))
    )
    exported_ids = set(exported_rows.scalars().all())
    spotify_playlists = [playlist for playlist in spotify_playlists if playlist["id"] not in exported_ids]
    spotify_ids = {playlist["id"] for playlist in spotify_playlists}

    existing_result = await session.execute(select(Playlist.spotify_id).where(Playlist.user_id == user_id))
    existing_spotify_ids = set(existing_result.scalars().all())

    synced_playlists = 0
    synced_tracks = 0
    skipped_playlists: list[dict[str, str]] = []

    total_playlists = len(spotify_playlists)
    for index, playlist_data in enumerate(spotify_playlists, start=1):
        spotify_id = playlist_data["id"]
        playlist_name = playlist_data.get("name") or "Untitled playlist"
        logger.info(
            "Syncing playlist %d/%d: %s (%s)",
            index,
            total_playlists,
            playlist_name,
            spotify_id,
        )
        playlist = await _upsert_playlist(session, user_id, playlist_data, synced_at=synced_at)

        try:
            track_items = await fetch_playlist_track_items(access_token, playlist_data)
        except SpotifyApiError as exc:
            if exc.status_code in {403, 404}:
                logger.warning(
                    "Skipped playlist %s (%s): Spotify returned %s",
                    playlist_name,
                    spotify_id,
                    exc.status_code,
                )
                # Spotify only hands a playlist's songs to its owner for some apps. A playlist
                # someone else made (a Mimic starter playlist) is filled in another way.
                borrowed = await _borrow_playlist_tracks(session, playlist, playlist_data)
                if borrowed is not None:
                    synced_tracks += borrowed
                    synced_playlists += 1
                    logger.info("Filled %s with %d tracks from its owner's copy", playlist_name, borrowed)
                    continue
                skipped_playlists.append(
                    {
                        "spotify_id": spotify_id,
                        "name": playlist_name,
                        "reason": "Spotify denied access to this playlist's tracks",
                    }
                )
                synced_playlists += 1
                continue
            raise

        if not track_items and (playlist_data.get("tracks") or {}).get("total"):
            # Spotify says the playlist has songs but returned none of them.
            borrowed = await _borrow_playlist_tracks(session, playlist, playlist_data)
            if borrowed:
                synced_tracks += borrowed
                synced_playlists += 1
                logger.info("Filled %s with %d tracks from its owner's copy", playlist_name, borrowed)
                continue

        await session.execute(delete(PlaylistTrack).where(PlaylistTrack.playlist_id == playlist.id))

        position = 0
        for item in track_items:
            track = _map_track(playlist.id, item, position)
            if track is None:
                continue
            session.add(track)
            position += 1
            synced_tracks += 1

        playlist.track_count = position
        synced_playlists += 1
        logger.info("Synced %d tracks for %s", position, playlist_name)

    # A playlist made in Mimic is not on Spotify and must not be mistaken for a removed one.
    removed_spotify_ids = {
        playlist_id for playlist_id in existing_spotify_ids - spotify_ids if not playlist_id.startswith("mimic.")
    }
    if removed_spotify_ids:
        logger.info("Removing %d playlists no longer on Spotify", len(removed_spotify_ids))
        await session.execute(
            delete(Playlist).where(
                Playlist.user_id == user_id,
                Playlist.spotify_id.in_(removed_spotify_ids),
            )
        )

    await session.commit()

    logger.info(
        "Playlist sync complete for user %s: %d playlists, %d tracks, %d skipped, %d removed",
        user_id,
        synced_playlists,
        synced_tracks,
        len(skipped_playlists),
        len(removed_spotify_ids),
    )

    return {
        "playlists_synced": synced_playlists,
        "tracks_synced": synced_tracks,
        "playlists_removed": len(removed_spotify_ids),
        "playlists_skipped": len(skipped_playlists),
        "skipped_playlists": skipped_playlists,
        "synced_at": synced_at.isoformat(),
    }


async def sync_user_playlists_task(user_id: uuid.UUID) -> None:
    logger.info("Background playlist sync started for user %s", user_id)
    async with async_session_factory() as session:
        try:
            await sync_user_playlists(session, user_id)
        except Exception:
            logger.exception("Background playlist sync failed for user %s", user_id)
            await session.rollback()
            raise
    logger.info("Background playlist sync finished for user %s", user_id)

    async with async_session_factory() as session:
        pending_lyrics = await count_tracks_needing_lyrics(session, user_id)

    if pending_lyrics:
        logger.info("%d tracks need lyrics for user %s — starting lyrics sync", pending_lyrics, user_id)
        await sync_user_lyrics_task(user_id)
    else:
        logger.info("All tracks already have cached lyrics for user %s — skipping lyrics sync", user_id)
