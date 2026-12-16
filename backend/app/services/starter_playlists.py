"""The playlist suggested to new users during onboarding, one per study language.

Which playlist is suggested comes from configuration (STARTER_PLAYLIST_JA and so on, a Spotify
playlist link or id). Its name, description, artwork and counts are read from Spotify, and saving
it follows the playlist on the user's Spotify account so the normal library sync picks it up.
"""

import re
from pathlib import Path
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
        "nl": settings.starter_playlist_nl,
        "pl": settings.starter_playlist_pl,
        "tr": settings.starter_playlist_tr,
        "vi": settings.starter_playlist_vi,
        "sv": settings.starter_playlist_sv,
        "da": settings.starter_playlist_da,
        "id": settings.starter_playlist_id,
        "fi": settings.starter_playlist_fi,
        "zh": settings.starter_playlist_zh,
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


STARTER_COVERS_DIR = Path(__file__).resolve().parent.parent / "data" / "starter_covers"


def starter_cover_path(language: str) -> Path | None:
    """The cover picture drawn for a language's starter playlist, if there is one."""
    code = (language or "").strip().lower()
    if not re.fullmatch(r"[a-z]{2}", code):
        return None
    path = STARTER_COVERS_DIR / f"{code}.jpg"
    return path if path.is_file() else None


def starter_cover_url(playlist_id: str | None) -> str | None:
    """Mimic's own cover for a YouTube starter playlist, as a public address.

    A YouTube playlist has no cover of its own to read, only the thumbnail of its first
    video. None for any other playlist, or when the server's public address is not set.
    """
    base = (get_settings().public_api_url or "").rstrip("/")
    if not base or not playlist_id or not playlist_id.startswith("yt."):
        return None
    youtube_id = playlist_id[len("yt.") :]
    for language, value in get_settings().starter_youtube_playlists.items():
        if parse_youtube_playlist_id(value) == youtube_id and starter_cover_path(language):
            return f"{base}/starter-covers/{language.lower()}.jpg"
    return None


def starter_cover_languages() -> list[str]:
    """The languages a cover has been drawn for."""
    return sorted(path.stem for path in STARTER_COVERS_DIR.glob("??.jpg"))


def public_image_url(image_url: str | None) -> str | None:
    """A cover stored as a path on this server ("/starter-covers/it.jpg"), as a full address.

    Left as a path when the server's public address is not set; the app then adds its own.
    """
    if not image_url or not image_url.startswith("/"):
        return image_url
    base = (get_settings().public_api_url or "").rstrip("/")
    return f"{base}{image_url}" if base else image_url
