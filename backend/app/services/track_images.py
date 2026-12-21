import logging
import uuid

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import DiscoveredSong, PlaylistTrack
from app.services.image_cache import get_cached_image, store_cached_image
from app.services.spotify_api import fetch_track
from app.services.spotify_tokens import get_valid_spotify_access_token

logger = logging.getLogger(__name__)

DEFAULT_IMAGE_MEDIA_TYPE = "image/jpeg"


def _cache_key(spotify_track_id: str, preferred_size: int | None) -> str:
    size_part = str(preferred_size) if preferred_size is not None else "default"
    return f"track:{spotify_track_id}:{size_part}"


def pick_album_image_url(album: dict, *, preferred_size: int | None = None) -> str | None:
    images = album.get("images") or []
    if not images:
        return None

    if preferred_size is None:
        return images[0].get("url")

    def sort_key(image: dict) -> tuple[int, int]:
        height = image.get("height") or 0
        return (abs(height - preferred_size), -height)

    return min(images, key=sort_key).get("url")


async def _stored_track_image_url(
    session: AsyncSession,
    spotify_track_id: str,
    *,
    preferred_size: int | None,
) -> str | None:
    """Artwork URL saved with the playlist sync, so showing a cover needs no Spotify API call."""
    result = await session.execute(
        select(PlaylistTrack.album_images)
        .where(
            PlaylistTrack.spotify_track_id == spotify_track_id,
            PlaylistTrack.album_images.is_not(None),
        )
        .limit(1)
    )
    images = result.scalar_one_or_none()
    if not isinstance(images, list) or not images:
        # A song opened from search or the charts, in nobody's playlist yet.
        images = await session.scalar(
            select(DiscoveredSong.album_images).where(DiscoveredSong.spotify_track_id == spotify_track_id)
        )
    if not isinstance(images, list) or not images:
        return None
    return pick_album_image_url({"images": images}, preferred_size=preferred_size)


async def _find_track_image_url(
    session: AsyncSession,
    user_id: uuid.UUID,
    spotify_track_id: str,
    *,
    preferred_size: int | None,
) -> tuple[str, str]:
    cached = get_cached_image(_cache_key(spotify_track_id, preferred_size))
    if cached is not None:
        return cached.source_url, cached.media_type

    stored_url = await _stored_track_image_url(session, spotify_track_id, preferred_size=preferred_size)
    if stored_url:
        return stored_url, DEFAULT_IMAGE_MEDIA_TYPE

    # Tracks synced before artwork was stored: ask Spotify for this one track.
    access_token = await get_valid_spotify_access_token(session, user_id)
    return await resolve_track_image_url(access_token, spotify_track_id, preferred_size=preferred_size)


async def resolve_track_image_url(
    access_token: str,
    spotify_track_id: str,
    *,
    preferred_size: int | None = None,
) -> tuple[str, str]:
    cache_key = _cache_key(spotify_track_id, preferred_size)
    settings = get_settings()
    cached = get_cached_image(cache_key)
    if cached is not None:
        return cached.source_url, cached.media_type

    track = await fetch_track(access_token, spotify_track_id)
    album = track.get("album") or {}
    image_url = pick_album_image_url(album, preferred_size=preferred_size)
    if not image_url:
        raise LookupError("Track has no album artwork")

    store_cached_image(
        cache_key,
        source_url=image_url,
        media_type=DEFAULT_IMAGE_MEDIA_TYPE,
        data=None,
        ttl_seconds=settings.track_image_cache_ttl_seconds,
    )
    logger.debug("Cached track image URL for %s", spotify_track_id)
    return image_url, DEFAULT_IMAGE_MEDIA_TYPE


async def fetch_track_image_bytes(
    session: AsyncSession,
    user_id: uuid.UUID,
    spotify_track_id: str,
    *,
    preferred_size: int | None = None,
) -> tuple[bytes, str]:
    cache_key = _cache_key(spotify_track_id, preferred_size)
    settings = get_settings()

    cached = get_cached_image(cache_key)
    if cached is not None and cached.data is not None:
        return cached.data, cached.media_type

    image_url, media_type = await _find_track_image_url(
        session,
        user_id,
        spotify_track_id,
        preferred_size=preferred_size,
    )

    cached = get_cached_image(cache_key)
    if cached is not None and cached.data is not None:
        return cached.data, cached.media_type

    async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
        response = await client.get(image_url)
        response.raise_for_status()
        data = response.content
        media_type = response.headers.get("content-type", media_type).split(";", 1)[0].strip()

    store_cached_image(
        cache_key,
        source_url=image_url,
        media_type=media_type,
        data=data,
        ttl_seconds=settings.track_image_cache_ttl_seconds,
    )
    logger.debug("Cached proxied track image bytes for %s (%d bytes)", spotify_track_id, len(data))
    return data, media_type


async def resolve_track_image_redirect(
    session: AsyncSession,
    user_id: uuid.UUID,
    spotify_track_id: str,
    *,
    preferred_size: int | None = None,
) -> tuple[str, str]:
    return await _find_track_image_url(
        session,
        user_id,
        spotify_track_id,
        preferred_size=preferred_size,
    )
