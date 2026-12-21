import asyncio
import logging

import httpx
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.config import get_settings
from app.data.supported_languages import validate_language_code
from app.db.models import User
from app.db.session import get_session
from app.services.spotify_api import SPOTIFY_API_BASE, SpotifyApiError
from app.services.spotify_tokens import get_valid_spotify_access_token
from app.services.tracks import list_user_tracks_with_lyrics
from app.services.track_images import fetch_track_image_bytes, resolve_track_image_redirect
from app.services.track_meaning import TrackMeaningConfigError, get_or_generate_track_meaning
from app.services.openai_client import OpenAIError

router = APIRouter(prefix="/tracks", tags=["tracks"])
logger = logging.getLogger(__name__)


class TrackLyricsDetail(BaseModel):
    body: str
    language: str | None = None
    provider: str
    synced_at: datetime | None = None


class TrackResponse(BaseModel):
    spotify_track_id: str
    name: str
    artists: list[str]
    album_name: str | None = None
    duration_ms: int | None = None
    spotify_uri: str | None = None
    lyrics: TrackLyricsDetail


class TracksListResponse(BaseModel):
    total: int
    language: str | None = None
    tracks: list[TrackResponse]


class TrackMeaningResponse(BaseModel):
    spotify_track_id: str
    track_name: str
    artist_name: str
    language: str
    meaning: str
    cached: bool
    model_name: str | None = None
    created_at: datetime


def _resolve_meaning_language(user: User, language: str | None) -> str:
    raw = language or user.preferred_language
    if raw is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="language is required when no preferred_language is set on the user profile",
        )
    try:
        return validate_language_code(raw)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


def _image_cache_control() -> dict[str, str]:
    max_age = get_settings().track_image_cache_ttl_seconds
    return {"Cache-Control": f"public, max-age={max_age}"}


def _pick_device(response: httpx.Response) -> str | None:
    """An open Spotify device to play on, preferring the phone. None when there is none."""
    if response.is_error:
        return None
    try:
        devices = response.json().get("devices") or []
    except ValueError:
        return None
    usable = [d for d in devices if d.get("id") and not d.get("is_restricted")]
    usable.sort(key=lambda d: (not d.get("is_active"), d.get("type") != "Smartphone"))
    return usable[0]["id"] if usable else None


async def _seek(client: httpx.AsyncClient, headers: dict[str, str], position_ms: int) -> httpx.Response:
    return await client.put(
        f"{SPOTIFY_API_BASE}/me/player/seek",
        params={"position_ms": position_ms},
        headers=headers,
    )


class PlayTrackRequest(BaseModel):
    position_ms: int = 0


class PlayTrackResponse(BaseModel):
    playing: bool


@router.post("/pause", response_model=PlayTrackResponse)
async def pause_playback(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    """Pause whatever the user's Spotify is playing."""
    try:
        access_token = await get_valid_spotify_access_token(session, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.put(
            f"{SPOTIFY_API_BASE}/me/player/pause",
            headers={"Authorization": f"Bearer {access_token}"},
        )
    logger.info("Spotify pause: %s %s", response.status_code, response.text[:160])
    # Nothing playing (404) or already paused (403 "Restriction violated") is what was asked for.
    if response.is_error and response.status_code not in {403, 404}:
        logger.warning("Spotify pause failed: %s %s", response.status_code, response.text[:200])
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Spotify could not pause")
    return PlayTrackResponse(playing=False)


@router.post("/{spotify_track_id}/play", response_model=PlayTrackResponse)
async def play_track_from(
    spotify_track_id: str,
    body: PlayTrackRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    """Start the song in the user's Spotify at a given moment (Spotify Premium only)."""
    try:
        access_token = await get_valid_spotify_access_token(session, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    headers = {"Authorization": f"Bearer {access_token}"}
    position_ms = max(0, body.position_ms)
    payload = {"uris": [f"spotify:track:{spotify_track_id}"], "position_ms": position_ms}
    async with httpx.AsyncClient(timeout=15.0) as client:
        # If this song is already loaded in Spotify, moving within it is the reliable way.
        state = await client.get(f"{SPOTIFY_API_BASE}/me/player", headers=headers)
        current: dict = {}
        if state.status_code == 200:
            try:
                current = state.json() or {}
            except ValueError:
                current = {}
        if (current.get("item") or {}).get("id") == spotify_track_id:
            seek = await _seek(client, headers, position_ms)
            if not seek.is_error:
                if not current.get("is_playing"):
                    await client.put(f"{SPOTIFY_API_BASE}/me/player/play", headers=headers)
                logger.info("Spotify seek within current track: %s", seek.status_code)
                return PlayTrackResponse(playing=True)

        response = await client.put(f"{SPOTIFY_API_BASE}/me/player/play", json=payload, headers=headers)
        if response.status_code == 404:
            # Nothing is playing right now. If Spotify is open somewhere, start it there.
            device_id = _pick_device(
                await client.get(f"{SPOTIFY_API_BASE}/me/player/devices", headers=headers)
            )
            if device_id:
                response = await client.put(
                    f"{SPOTIFY_API_BASE}/me/player/play",
                    params={"device_id": device_id},
                    json=payload,
                    headers=headers,
                )
        logger.info("Spotify play at %sms: %s", position_ms, response.status_code)
        if not response.is_error and position_ms > 0:
            # Some Spotify apps ignore the starting position, so move there once the song has loaded.
            for delay in (0.8, 1.2):
                await asyncio.sleep(delay)
                seek = await _seek(client, headers, position_ms)
                logger.info("Spotify follow-up seek: %s", seek.status_code)
                if not seek.is_error:
                    break

    if response.status_code == 404:
        # Spotify is not open on any of the user's devices.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="no_active_device")
    if response.status_code in {401, 403}:
        reason = ""
        try:
            reason = str(response.json().get("error", {}).get("reason") or "")
        except ValueError:
            pass
        detail = "premium_required" if reason == "PREMIUM_REQUIRED" else "permission_required"
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
    if response.is_error:
        logger.warning("Spotify play failed: %s %s", response.status_code, response.text[:200])
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Spotify could not start playback")
    return PlayTrackResponse(playing=True)


@router.get("/{spotify_track_id}/image")
async def get_track_image(
    spotify_track_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    redirect: Annotated[
        bool,
        Query(description="If true, redirect to Spotify CDN URL instead of proxying bytes"),
    ] = False,
    size: Annotated[
        int | None,
        Query(ge=16, le=2048, description="Preferred image height in pixels"),
    ] = None,
):
    try:
        if redirect:
            image_url, _ = await resolve_track_image_redirect(
                session,
                current_user.id,
                spotify_track_id,
                preferred_size=size,
            )
            return RedirectResponse(
                url=image_url,
                status_code=status.HTTP_307_TEMPORARY_REDIRECT,
                headers=_image_cache_control(),
            )

        data, media_type = await fetch_track_image_bytes(
            session,
            current_user.id,
            spotify_track_id,
            preferred_size=size,
        )
        return Response(
            content=data,
            media_type=media_type,
            headers=_image_cache_control(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SpotifyApiError as exc:
        if exc.status_code == 404:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found") from exc
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to fetch track image from Spotify",
        ) from exc


class TrackImageUrlResponse(BaseModel):
    url: str


@router.get("/{spotify_track_id}/image-url", response_model=TrackImageUrlResponse)
async def get_track_image_url(
    spotify_track_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    size: Annotated[
        int | None,
        Query(ge=16, le=2048, description="Preferred image height in pixels"),
    ] = None,
) -> TrackImageUrlResponse:
    """Public artwork address for a track, for clients that cannot send a login with image requests."""
    try:
        image_url, _ = await resolve_track_image_redirect(
            session,
            current_user.id,
            spotify_track_id,
            preferred_size=size,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except SpotifyApiError as exc:
        if exc.status_code == 404:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found") from exc
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to fetch track image from Spotify",
        ) from exc
    return TrackImageUrlResponse(url=image_url)


@router.get("/{spotify_track_id}/meaning", response_model=TrackMeaningResponse)
async def get_track_meaning(
    spotify_track_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    language: Annotated[
        str | None,
        Query(description="Learner language context (defaults to user's preferred language)"),
    ] = None,
) -> TrackMeaningResponse:
    normalized_language = _resolve_meaning_language(current_user, language)

    try:
        row, cached = await get_or_generate_track_meaning(
            session,
            spotify_track_id=spotify_track_id.strip(),
            language=normalized_language,
        )
    except TrackMeaningConfigError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except OpenAIError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return TrackMeaningResponse(
        spotify_track_id=row.spotify_track_id,
        track_name=row.track_name,
        artist_name=row.artist_name,
        language=row.language,
        meaning=row.meaning,
        cached=cached,
        model_name=row.model_name,
        created_at=row.created_at,
    )


@router.get("", response_model=TracksListResponse)
async def list_tracks(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    language: Annotated[
        str | None,
        Query(description="Override lyrics language filter (defaults to user's preferred language)"),
    ] = None,
):
    language_filter = language or current_user.preferred_language
    normalized_language = None
    if language_filter:
        try:
            normalized_language = validate_language_code(language_filter)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if normalized_language is None:
        logger.info("No language preference set for user %s — returning empty track list", current_user.id)
        return TracksListResponse(total=0, language=None, tracks=[])

    rows = await list_user_tracks_with_lyrics(
        session,
        current_user.id,
        language=normalized_language,
    )
    logger.info(
        "Listed %d tracks with lyrics for user %s (language=%s)",
        len(rows),
        current_user.id,
        normalized_language,
    )

    tracks = [
        TrackResponse(
            spotify_track_id=row.spotify_track_id,
            name=row.name,
            artists=row.artists,
            album_name=row.album_name,
            duration_ms=row.duration_ms,
            spotify_uri=row.spotify_uri,
            lyrics=TrackLyricsDetail(
                body=row.lyrics_body,
                language=row.lyrics_language,
                provider=row.lyrics_provider,
                synced_at=row.lyrics_synced_at,
            ),
        )
        for row in rows
    ]

    return TracksListResponse(
        total=len(tracks),
        language=normalized_language,
        tracks=tracks,
    )


class AppleMusicSongResponse(BaseModel):
    # Apple Music catalogue id of this song, or None when Apple Music does not have it.
    song_id: str | None = None


@router.get("/{spotify_track_id}/apple-music-song", response_model=AppleMusicSongResponse)
async def apple_music_song(
    spotify_track_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    """Where a song stored under another service's id lives on Apple Music.

    Used to play a line of a starter-playlist song for someone who listens on Apple Music.
    The answer is looked up once and then shared by everyone.
    """
    from sqlalchemy import select

    from app.auth.apple import AppleNotConfiguredError
    from app.db.models import AppleMusicCredential, PlaylistTrack, TrackLink
    from app.services.apple_music import ID_PREFIX, AppleMusicError, find_catalog_song

    if spotify_track_id.startswith(ID_PREFIX):
        song_id = spotify_track_id[len(ID_PREFIX) :]
        return AppleMusicSongResponse(song_id=song_id if song_id.isdigit() else None)

    link = await session.get(TrackLink, spotify_track_id)
    if link is not None:
        return AppleMusicSongResponse(song_id=link.apple_song_id)

    track = await session.scalar(
        select(PlaylistTrack).where(PlaylistTrack.spotify_track_id == spotify_track_id).limit(1)
    )
    if track is None:
        # A song opened from search or the charts, in nobody's playlist yet.
        from app.db.models import DiscoveredSong

        track = await session.get(DiscoveredSong, spotify_track_id)
    if track is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found")
    storefront = await session.scalar(
        select(AppleMusicCredential.storefront).where(AppleMusicCredential.user_id == current_user.id)
    )
    try:
        song_id = await find_catalog_song(
            name=track.name,
            artists=list(track.artists or []),
            duration_ms=track.duration_ms,
            storefront=storefront,
        )
    except (AppleNotConfiguredError, AppleMusicError, httpx.HTTPError) as exc:
        # Not stored: a failed search says nothing about whether the song exists.
        logger.warning("Apple Music search failed for %s: %s", spotify_track_id, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail="Apple Music could not be searched"
        ) from exc
    session.add(TrackLink(spotify_track_id=spotify_track_id, apple_song_id=song_id))
    await session.commit()
    return AppleMusicSongResponse(song_id=song_id)
