"""Reading a person's Apple Music library and storing it like a Spotify one.

Apple Music playlists and songs go into the same tables as Spotify's, with their ids
prefixed "am." so the two can never collide. Everything built on those tables (lyrics,
translations, flashcards) then works for either service.
"""

import logging
import re
import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.apple import developer_token
from app.auth.encryption import decrypt_token, encrypt_token
from app.db.models import AppleMusicCredential, Playlist, PlaylistTrack

logger = logging.getLogger(__name__)

APPLE_MUSIC_API = "https://api.music.apple.com"
ID_PREFIX = "am."
LIBRARY_PLAYLIST_ID = f"{ID_PREFIX}library"
PAGE_SIZE = 100
MAX_PLAYLIST_TRACKS = 500
MAX_LIBRARY_SONGS = 300
ARTWORK_SIZES = (640, 300, 64)


class AppleMusicError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def is_apple_music_id(value: str | None) -> bool:
    return bool(value) and value.startswith(ID_PREFIX)


def artwork_images(artwork: dict | None) -> list[dict] | None:
    """Apple's artwork template as a largest-first list, the shape Spotify artwork is stored in."""
    url = (artwork or {}).get("url")
    if not url:
        return None
    if "{w}" not in url:
        return [{"url": url, "height": None, "width": None}]
    return [
        {"url": url.replace("{w}", str(size)).replace("{h}", str(size)), "height": size, "width": size}
        for size in ARTWORK_SIZES
    ]


def map_song(item: dict, *, storefront: str | None) -> dict | None:
    """One library song as the fields of a stored playlist track, or None if it is not a song."""
    attributes = item.get("attributes") or {}
    name = attributes.get("name")
    if not name:
        return None
    play_params = attributes.get("playParams") or {}
    if play_params.get("kind") not in (None, "song"):
        return None  # music videos and uploads of other kinds have no lyrics to learn from
    catalog_id = play_params.get("catalogId")
    if not catalog_id and re.fullmatch(r"\d+", str(play_params.get("id") or "")):
        catalog_id = play_params["id"]
    # The catalogue id is the same for everyone, so lyrics are fetched once and shared.
    song_id = str(catalog_id or item.get("id") or "")
    if not song_id:
        return None
    link = f"https://music.apple.com/{storefront or 'us'}/song/{catalog_id}" if catalog_id else None
    artist = attributes.get("artistName")
    return {
        "spotify_track_id": f"{ID_PREFIX}{song_id}"[:64],
        "name": name[:512],
        "artists": [artist] if artist else [],
        "album_name": attributes.get("albumName"),
        "album_images": artwork_images(attributes.get("artwork")),
        "duration_ms": attributes.get("durationInMillis"),
        "spotify_uri": link,
    }


async def _get(client: httpx.AsyncClient, music_user_token: str, path: str, params: dict | None = None) -> dict:
    response = await client.get(
        f"{APPLE_MUSIC_API}{path}",
        params=params,
        headers={
            "Authorization": f"Bearer {developer_token()}",
            "Music-User-Token": music_user_token,
        },
    )
    if response.is_error:
        raise AppleMusicError(response.status_code, response.text[:200])
    return response.json()


async def _get_all(client: httpx.AsyncClient, music_user_token: str, path: str, *, limit: int) -> list[dict]:
    items: list[dict] = []
    page = await _get(client, music_user_token, path, {"limit": PAGE_SIZE})
    while True:
        items.extend(page.get("data") or [])
        next_path = page.get("next")
        if not next_path or len(items) >= limit:
            return items[:limit]
        page = await _get(client, music_user_token, next_path)


async def fetch_storefront(music_user_token: str) -> str | None:
    async with httpx.AsyncClient(timeout=20.0) as client:
        try:
            data = await _get(client, music_user_token, "/v1/me/storefront")
        except (AppleMusicError, httpx.HTTPError) as exc:
            logger.warning("Could not read Apple Music storefront: %s", exc)
            return None
    rows = data.get("data") or []
    return rows[0].get("id") if rows else None


async def save_music_user_token(session: AsyncSession, user_id: uuid.UUID, music_user_token: str) -> None:
    storefront = await fetch_storefront(music_user_token)
    credential = await session.scalar(
        select(AppleMusicCredential).where(AppleMusicCredential.user_id == user_id)
    )
    if credential is None:
        credential = AppleMusicCredential(user_id=user_id, music_user_token="")
        session.add(credential)
    credential.music_user_token = encrypt_token(music_user_token)
    credential.storefront = storefront
    await session.commit()


async def has_apple_music(session: AsyncSession, user_id: uuid.UUID) -> bool:
    found = await session.scalar(
        select(AppleMusicCredential.id).where(AppleMusicCredential.user_id == user_id)
    )
    return found is not None


async def _replace_tracks(session: AsyncSession, playlist: Playlist, songs: list[dict]) -> int:
    await session.execute(delete(PlaylistTrack).where(PlaylistTrack.playlist_id == playlist.id))
    for position, song in enumerate(songs):
        session.add(PlaylistTrack(playlist_id=playlist.id, position=position, **song))
    playlist.track_count = len(songs)
    return len(songs)


async def _upsert_playlist(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    playlist_id: str,
    name: str,
    description: str | None,
    image_url: str | None,
    synced_at: datetime,
) -> Playlist:
    playlist = await session.scalar(
        select(Playlist).where(Playlist.user_id == user_id, Playlist.spotify_id == playlist_id)
    )
    if playlist is None:
        playlist = Playlist(user_id=user_id, spotify_id=playlist_id, name=name)
        session.add(playlist)
    playlist.name = name[:512]
    playlist.description = description
    playlist.image_url = image_url
    playlist.synced_at = synced_at
    await session.flush()
    return playlist


async def sync_apple_music_playlists(session: AsyncSession, user_id: uuid.UUID) -> dict:
    """Bring the person's Apple Music playlists and library songs into Mimic."""
    credential = await session.scalar(
        select(AppleMusicCredential).where(AppleMusicCredential.user_id == user_id)
    )
    if credential is None:
        raise ValueError("Apple Music is not connected")
    music_user_token = decrypt_token(credential.music_user_token)
    storefront = credential.storefront
    synced_at = datetime.now(UTC)
    synced_playlists = 0
    synced_tracks = 0
    seen_ids: set[str] = set()

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            playlists = await _get_all(client, music_user_token, "/v1/me/library/playlists", limit=200)
        except AppleMusicError as exc:
            if exc.status_code in {401, 403}:
                # The person revoked access or the token ran out: ask again at next sign-in.
                await session.delete(credential)
                await session.commit()
                raise ValueError("Apple Music access has expired. Sign in again to reconnect.") from exc
            raise

        for data in playlists:
            attributes = data.get("attributes") or {}
            apple_id = data.get("id")
            if not apple_id:
                continue
            try:
                items = await _get_all(
                    client,
                    music_user_token,
                    f"/v1/me/library/playlists/{apple_id}/tracks",
                    limit=MAX_PLAYLIST_TRACKS,
                )
            except AppleMusicError as exc:
                if exc.status_code != 404:  # Apple answers 404 for an empty playlist
                    logger.warning("Skipped Apple Music playlist %s: %s", apple_id, exc.message)
                    continue
                items = []
            songs = [song for item in items if (song := map_song(item, storefront=storefront))]
            images = artwork_images(attributes.get("artwork"))
            playlist = await _upsert_playlist(
                session,
                user_id,
                playlist_id=f"{ID_PREFIX}{apple_id}"[:64],
                name=attributes.get("name") or "Untitled playlist",
                description=(attributes.get("description") or {}).get("standard"),
                image_url=images[0]["url"] if images else None,
                synced_at=synced_at,
            )
            seen_ids.add(playlist.spotify_id)
            synced_tracks += await _replace_tracks(session, playlist, songs)
            synced_playlists += 1

        # Many people keep songs in their library without making playlists.
        try:
            library_items = await _get_all(
                client, music_user_token, "/v1/me/library/songs", limit=MAX_LIBRARY_SONGS
            )
        except AppleMusicError as exc:
            logger.warning("Could not read Apple Music library songs: %s", exc.message)
            library_items = []

    library_songs = [song for item in library_items if (song := map_song(item, storefront=storefront))]
    if library_songs:
        first_images = library_songs[0]["album_images"] or []
        library = await _upsert_playlist(
            session,
            user_id,
            playlist_id=LIBRARY_PLAYLIST_ID,
            name="Library songs",
            description="Songs saved in your Apple Music library",
            image_url=first_images[0]["url"] if first_images else None,
            synced_at=synced_at,
        )
        seen_ids.add(library.spotify_id)
        synced_tracks += await _replace_tracks(session, library, library_songs)
        synced_playlists += 1

    # Only Apple Music playlists are cleaned up here: a starter playlist added in Mimic stays.
    existing = await session.execute(select(Playlist.spotify_id).where(Playlist.user_id == user_id))
    removed = {
        playlist_id
        for playlist_id in existing.scalars().all()
        if is_apple_music_id(playlist_id) and playlist_id not in seen_ids
    }
    if removed:
        await session.execute(
            delete(Playlist).where(Playlist.user_id == user_id, Playlist.spotify_id.in_(removed))
        )
    await session.commit()
    logger.info(
        "Apple Music sync complete for user %s: %d playlists, %d tracks, %d removed",
        user_id,
        synced_playlists,
        synced_tracks,
        len(removed),
    )
    return {
        "playlists_synced": synced_playlists,
        "tracks_synced": synced_tracks,
        "playlists_removed": len(removed),
        "playlists_skipped": 0,
        "skipped_playlists": [],
        "synced_at": synced_at.isoformat(),
    }
