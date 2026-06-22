import logging
import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.data.supported_languages import SUPPORTED_LANGUAGES, SupportedLanguage
from app.db.session import get_session
from app.services.playlist_items import ParsedPlaylistTrack, parse_playlist_items
from app.services.spotify_api import SpotifyApiError, fetch_playlist, fetch_playlist_items_by_id
from app.services.spotify_service_account import get_spotify_token_for_public_api

router = APIRouter(prefix="/public", tags=["public"])
logger = logging.getLogger(__name__)

SPOTIFY_PLAYLIST_ID_PATTERN = re.compile(r"^[a-zA-Z0-9]{22}$")


class PublicPlaylistResponse(BaseModel):
    spotify_id: str
    name: str
    description: str | None = None
    spotify_uri: str | None = None
    public: bool
    collaborative: bool
    owner_display_name: str | None = None
    track_count: int
    image_url: str | None = None
    tracks: list[ParsedPlaylistTrack]


def _normalize_playlist_id(playlist_id: str) -> str:
    value = playlist_id.strip()
    if value.startswith("spotify:playlist:"):
        value = value.removeprefix("spotify:playlist:")
    if "open.spotify.com/playlist/" in value:
        value = value.split("open.spotify.com/playlist/", 1)[1].split("?", 1)[0]
    if not SPOTIFY_PLAYLIST_ID_PATTERN.fullmatch(value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Spotify playlist ID",
        )
    return value


def _playlist_image_url(playlist_data: dict) -> str | None:
    images = playlist_data.get("images") or []
    if not images:
        return None
    return images[0].get("url")


def _handle_spotify_error(exc: SpotifyApiError) -> HTTPException:
    if exc.status_code == 401:
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Spotify requires user authentication for playlist items. "
                "Set SPOTIFY_SERVICE_REFRESH_TOKEN in .env or log in via "
                "/auth/spotify/login?consent=true."
            ),
        )
    if exc.status_code in {403, 404}:
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Playlist not found or not public",
        )
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail=f"Spotify request failed: {exc.message}",
    )


@router.get("/languages", response_model=list[SupportedLanguage])
async def list_supported_languages():
    return SUPPORTED_LANGUAGES


@router.get("/playlists/{playlist_id}/items", response_model=PublicPlaylistResponse)
async def get_public_playlist_items(
    playlist_id: str,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    spotify_id = _normalize_playlist_id(playlist_id)
    logger.info("Fetching public playlist %s", spotify_id)

    try:
        access_token = await get_spotify_token_for_public_api(session)
        playlist = await fetch_playlist(access_token, spotify_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except SpotifyApiError as exc:
        raise _handle_spotify_error(exc)

    if not playlist.get("public"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Playlist not found or not public",
        )

    try:
        raw_items = await fetch_playlist_items_by_id(access_token, spotify_id)
    except SpotifyApiError as exc:
        raise _handle_spotify_error(exc)

    owner = playlist.get("owner") or {}
    tracks = parse_playlist_items(raw_items)
    logger.info("Fetched public playlist %s: %s (%d tracks)", spotify_id, playlist.get("name"), len(tracks))

    return PublicPlaylistResponse(
        spotify_id=playlist["id"],
        name=playlist.get("name") or "Untitled playlist",
        description=playlist.get("description"),
        spotify_uri=playlist.get("uri"),
        public=bool(playlist.get("public")),
        collaborative=bool(playlist.get("collaborative")),
        owner_display_name=owner.get("display_name"),
        track_count=len(tracks),
        image_url=_playlist_image_url(playlist),
        tracks=tracks,
    )
