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


async def sync_user_playlists(session: AsyncSession, user_id: uuid.UUID) -> dict:
    logger.info("Starting playlist sync for user %s", user_id)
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

    removed_spotify_ids = existing_spotify_ids - spotify_ids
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
