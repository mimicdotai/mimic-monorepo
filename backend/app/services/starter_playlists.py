"""The playlist suggested to new users during onboarding, one per study language.

Which playlist is suggested comes from configuration (STARTER_PLAYLIST_JA and so on, a Spotify
playlist link or id). Its name, description, artwork and counts are read from Spotify, and saving
it follows the playlist on the user's Spotify account so the normal library sync picks it up.
"""

import re
from dataclasses import dataclass

import httpx

from app.config import get_settings
from app.services.spotify_api import SPOTIFY_API_BASE, SpotifyApiError

_PLAYLIST_ID = re.compile(r"(?:playlist[/:])?([A-Za-z0-9]{16,40})(?:[?#/].*)?$")
REQUEST_TIMEOUT_SECONDS = 15.0


@dataclass(frozen=True)
class StarterPlaylist:
    spotify_id: str
    name: str
    description: str | None
    image_url: str | None
    saves: int | None
    track_count: int | None
    # The first few songs, to show what the playlist holds.
    tracks: tuple[dict, ...] = ()


def parse_playlist_id(value: str | None) -> str | None:
    """Accept a bare id, a spotify:playlist:... URI or an open.spotify.com/playlist/... link."""
    text = (value or "").strip()
    if not text:
        return None
    match = _PLAYLIST_ID.search(text)
    return match.group(1) if match else None


def starter_playlist_id(language: str | None) -> str | None:
    settings = get_settings()
    configured = {
        "ja": settings.starter_playlist_ja,
        "it": settings.starter_playlist_it,
        "fr": settings.starter_playlist_fr,
        "ne": settings.starter_playlist_ne,
        "no": settings.starter_playlist_no,
        "es": settings.starter_playlist_es,
        "pt": settings.starter_playlist_pt,
        "de": settings.starter_playlist_de,
        "ru": settings.starter_playlist_ru,
        "uk": settings.starter_playlist_uk,
        "ko": settings.starter_playlist_ko,
    }
    return parse_playlist_id(configured.get((language or "").strip().lower()))


def _raise_for_error(response: httpx.Response) -> None:
    if response.is_error:
        raise SpotifyApiError(
            status_code=response.status_code,
            message=response.text[:300],
            url=str(response.request.url),
        )


def _preview_tracks(data: dict, limit: int = 8) -> list[dict]:
    previews: list[dict] = []
    for item in ((data.get("tracks") or {}).get("items") or [])[: limit * 2]:
        track = item.get("track") if isinstance(item, dict) else None
        if not isinstance(track, dict) or not track.get("name"):
            continue
        images = (track.get("album") or {}).get("images") or []
        previews.append(
            {
                "name": track["name"],
                "artists": [artist.get("name") for artist in track.get("artists") or [] if artist.get("name")],
                # The last image is the smallest, which is all a list row needs.
                "image_url": images[-1].get("url") if images and isinstance(images[-1], dict) else None,
            }
        )
        if len(previews) >= limit:
            break
    return previews


async def fetch_starter_playlist(access_token: str, spotify_id: str) -> StarterPlaylist:
    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
        response = await client.get(
            f"{SPOTIFY_API_BASE}/playlists/{spotify_id}",
            params={"fields": (
                    "id,name,description,images,followers(total),"
                    "tracks(total,items(track(id,name,artists(name),album(images))))"
                )},
            headers={"Authorization": f"Bearer {access_token}"},
        )
    _raise_for_error(response)
    data = response.json()
    images = data.get("images") or []
    return StarterPlaylist(
        spotify_id=spotify_id,
        name=data.get("name") or "Playlist",
        description=(data.get("description") or "").strip() or None,
        image_url=images[0].get("url") if images and isinstance(images[0], dict) else None,
        saves=(data.get("followers") or {}).get("total"),
        track_count=(data.get("tracks") or {}).get("total"),
        tracks=tuple(_preview_tracks(data)),
    )


async def follow_playlist(access_token: str, spotify_id: str) -> None:
    """Save the playlist to the user's Spotify library (needs the playlist-modify scopes)."""
    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
        response = await client.put(
            f"{SPOTIFY_API_BASE}/playlists/{spotify_id}/followers",
            json={"public": False},
            headers={"Authorization": f"Bearer {access_token}"},
        )
    _raise_for_error(response)


_YOUTUBE_LIST = re.compile(r"[?&]list=([A-Za-z0-9_-]+)")
_YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{10,64}$")


def parse_youtube_playlist_id(value: str | None) -> str | None:
    """Accept a bare YouTube playlist id or a music.youtube.com/playlist?list=... link."""
    text = (value or "").strip()
    if not text:
        return None
    match = _YOUTUBE_LIST.search(text)
    if match:
        return match.group(1)
    return text if _YOUTUBE_ID.fullmatch(text) else None


def starter_youtube_playlist_id(language: str | None) -> str | None:
    """The YouTube playlist suggested for a study language, if one is set up."""
    configured = get_settings().starter_youtube_playlists
    return parse_youtube_playlist_id(configured.get((language or "").strip().lower()))


def starter_youtube_playlist_ids() -> set[str]:
    """Every YouTube starter playlist id, whatever the language."""
    configured = get_settings().starter_youtube_playlists
    return {playlist_id for value in configured.values() if (playlist_id := parse_youtube_playlist_id(value))}
