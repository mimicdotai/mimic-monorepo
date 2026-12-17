"""Saving a playlist made in Mimic to the learner's own Spotify, Apple Music or YouTube Music.

The playlist shown in Mimic stays the one stored here (it keeps its cover). The copy on the
music service is remembered in playlists.exported_id so a later sync does not bring it back
as a second playlist.
"""

import logging
import re
from dataclasses import dataclass

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.apple import developer_token
from app.auth.encryption import decrypt_token
from app.auth.google import YOUTUBE_WRITE_SCOPE
from app.db.models import (
    AppleMusicCredential,
    GoogleCredential,
    Playlist,
    PlaylistTrack,
    SpotifyCredential,
    TrackLink,
    User,
)
from app.services.apple_music import APPLE_MUSIC_API
from app.services.apple_music import ID_PREFIX as APPLE_PREFIX
from app.services.spotify_tokens import get_valid_spotify_access_token
from app.services.youtube_music import ID_PREFIX as YOUTUBE_PREFIX
from app.services.youtube_music import YOUTUBE_API, get_valid_google_access_token

logger = logging.getLogger(__name__)

SPOTIFY_API = "https://api.spotify.com/v1"
SPOTIFY_WRITE_SCOPES = frozenset({"playlist-modify-private", "playlist-modify-public"})
DESCRIPTION = "Made in Mimic for learning a language with music."

SAVED = "saved"
# The music service has not been allowed to add playlists yet; the app asks and tries again.
NEEDS_PERMISSION = "needs_permission"
# YouTube only lets Mimic add so much in one day.
LIMIT = "limit"
FAILED = "failed"


@dataclass
class ExportResult:
    status: str
    service: str
    added: int = 0
    total: int = 0


class _Refused(Exception):
    """The music service turned the request down."""

    def __init__(self, status_code: int, text: str):
        super().__init__(text[:200])
        self.status_code = status_code
        self.text = text


async def _send(client: httpx.AsyncClient, method: str, url: str, *, headers: dict, **kwargs) -> dict:
    response = await client.request(method, url, headers=headers, **kwargs)
    if response.is_error:
        raise _Refused(response.status_code, response.text[:400])
    return response.json() if response.content else {}


async def _playlist_tracks(session: AsyncSession, playlist: Playlist) -> list[str]:
    rows = await session.execute(
        select(PlaylistTrack.spotify_track_id)
        .where(PlaylistTrack.playlist_id == playlist.id)
        .order_by(PlaylistTrack.position)
    )
    return list(rows.scalars().all())


# --- Spotify ---


async def _export_to_spotify(session: AsyncSession, user: User, playlist: Playlist, track_ids: list[str]) -> ExportResult:
    result = ExportResult(status=FAILED, service="spotify", total=len(track_ids))
    credential = await session.scalar(select(SpotifyCredential).where(SpotifyCredential.user_id == user.id))
    if credential is None or not SPOTIFY_WRITE_SCOPES & set((credential.scopes or "").split()):
        result.status = NEEDS_PERMISSION
        return result
    try:
        access_token = await get_valid_spotify_access_token(session, user.id)
    except ValueError:
        result.status = NEEDS_PERMISSION
        return result
    headers = {"Authorization": f"Bearer {access_token}"}
    uris = [
        f"spotify:track:{track_id}"
        for track_id in track_ids
        if not track_id.startswith((APPLE_PREFIX, YOUTUBE_PREFIX))
    ]
    body = {"name": playlist.name, "description": DESCRIPTION, "public": False}
    async with httpx.AsyncClient(timeout=20.0) as client:
        try:
            try:
                created = await _send(client, "POST", f"{SPOTIFY_API}/me/playlists", headers=headers, json=body)
            except _Refused as exc:
                if exc.status_code not in {404, 405}:
                    raise
                # Older Spotify apps make playlists under the person's user id instead.
                created = await _send(
                    client, "POST", f"{SPOTIFY_API}/users/{user.spotify_id}/playlists", headers=headers, json=body
                )
            playlist.exported_id = created["id"]
            await session.commit()
            for start in range(0, len(uris), 100):
                chunk = {"uris": uris[start : start + 100]}
                url = f"{SPOTIFY_API}/playlists/{created['id']}"
                try:
                    await _send(client, "POST", f"{url}/items", headers=headers, json=chunk)
                except _Refused as exc:
                    if exc.status_code not in {404, 405}:
                        raise
                    await _send(client, "POST", f"{url}/tracks", headers=headers, json=chunk)
                result.added += len(chunk["uris"])
        except _Refused as exc:
            logger.warning("Spotify export failed for user %s: %s %s", user.id, exc.status_code, exc.text[:160])
            if exc.status_code in {401, 403} and playlist.exported_id is None:
                result.status = NEEDS_PERMISSION
            return result
    result.status = SAVED
    return result


# --- Apple Music ---


async def _apple_song(session: AsyncSession, track_id: str) -> dict | None:
    """The song as Apple Music wants it named when adding it to a playlist."""
    if track_id.startswith(APPLE_PREFIX):
        apple_id = track_id.removeprefix(APPLE_PREFIX)
        # Catalogue songs have plain numbers; songs only in a person's library start with "i.".
        if re.fullmatch(r"\d+", apple_id):
            return {"id": apple_id, "type": "songs"}
        return {"id": apple_id, "type": "library-songs"}
    if track_id.startswith(YOUTUBE_PREFIX):
        return None
    link = await session.get(TrackLink, track_id)
    if link is None or not link.apple_song_id:
        return None
    return {"id": link.apple_song_id, "type": "songs"}


async def _export_to_apple_music(session: AsyncSession, user: User, playlist: Playlist, track_ids: list[str]) -> ExportResult:
    result = ExportResult(status=FAILED, service="apple_music", total=len(track_ids))
    credential = await session.scalar(
        select(AppleMusicCredential).where(AppleMusicCredential.user_id == user.id)
    )
    if credential is None:
        result.status = NEEDS_PERMISSION
        return result
    songs = [song for track_id in track_ids if (song := await _apple_song(session, track_id))]
    if not songs:
        return result
    headers = {
        "Authorization": f"Bearer {developer_token()}",
        "Music-User-Token": decrypt_token(credential.music_user_token),
    }
    body = {
        "attributes": {"name": playlist.name, "description": DESCRIPTION},
        "relationships": {"tracks": {"data": songs}},
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            created = await _send(
                client, "POST", f"{APPLE_MUSIC_API}/v1/me/library/playlists", headers=headers, json=body
            )
        except _Refused as exc:
            logger.warning("Apple Music export failed for user %s: %s %s", user.id, exc.status_code, exc.text[:160])
            if exc.status_code in {401, 403}:
                result.status = NEEDS_PERMISSION
            return result
    rows = created.get("data") or []
    if not rows or not rows[0].get("id"):
        return result
    playlist.exported_id = rows[0]["id"]
    await session.commit()
    result.status = SAVED
    result.added = len(songs)
    return result


# --- YouTube Music ---


def _youtube_reason(exc: _Refused) -> str:
    text = exc.text.lower()
    if "quota" in text or "ratelimit" in text:
        return LIMIT
    if exc.status_code == 401 or "insufficient" in text or "scope" in text:
        return NEEDS_PERMISSION
    return FAILED


async def _export_to_youtube_music(session: AsyncSession, user: User, playlist: Playlist, track_ids: list[str]) -> ExportResult:
    result = ExportResult(status=FAILED, service="youtube_music", total=len(track_ids))
    credential = await session.scalar(select(GoogleCredential).where(GoogleCredential.user_id == user.id))
    if credential is None or YOUTUBE_WRITE_SCOPE not in (credential.scopes or "").split():
        result.status = NEEDS_PERMISSION
        return result
    try:
        access_token = await get_valid_google_access_token(session, user.id)
    except ValueError:
        result.status = NEEDS_PERMISSION
        return result
    headers = {"Authorization": f"Bearer {access_token}"}
    video_ids = [
        track_id.removeprefix(YOUTUBE_PREFIX) for track_id in track_ids if track_id.startswith(YOUTUBE_PREFIX)
    ]
    async with httpx.AsyncClient(timeout=20.0) as client:
        try:
            created = await _send(
                client,
                "POST",
                f"{YOUTUBE_API}/playlists",
                headers=headers,
                params={"part": "snippet,status"},
                json={
                    "snippet": {"title": playlist.name[:150], "description": DESCRIPTION},
                    "status": {"privacyStatus": "private"},
                },
            )
        except _Refused as exc:
            logger.warning("YouTube export failed for user %s: %s %s", user.id, exc.status_code, exc.text[:160])
            result.status = _youtube_reason(exc)
            return result
        playlist.exported_id = created["id"]
        await session.commit()
        # YouTube takes one song at a time, in order.
        for video_id in video_ids:
            try:
                await _send(
                    client,
                    "POST",
                    f"{YOUTUBE_API}/playlistItems",
                    headers=headers,
                    params={"part": "snippet"},
                    json={
                        "snippet": {
                            "playlistId": created["id"],
                            "resourceId": {"kind": "youtube#video", "videoId": video_id},
                        }
                    },
                )
                result.added += 1
            except _Refused as exc:
                if _youtube_reason(exc) == LIMIT:
                    logger.warning("YouTube daily limit reached while saving for user %s", user.id)
                    # The playlist is there with the songs that fitted before the limit.
                    result.status = SAVED if result.added else LIMIT
                    return result
                logger.info("YouTube would not add video %s: %s", video_id, exc.text[:120])
    result.status = SAVED if result.added or not video_ids else FAILED
    return result


async def export_playlist(session: AsyncSession, user: User, playlist: Playlist) -> ExportResult:
    """Make a copy of the playlist in the learner's own music account."""
    service = user.music_service
    track_ids = await _playlist_tracks(session, playlist)
    if playlist.exported_id:
        return ExportResult(status=SAVED, service=service, added=len(track_ids), total=len(track_ids))
    exporter = {
        "spotify": _export_to_spotify,
        "apple_music": _export_to_apple_music,
        "youtube_music": _export_to_youtube_music,
    }[service]
    try:
        return await exporter(session, user, playlist, track_ids)
    except httpx.HTTPError as exc:
        logger.warning("Playlist export to %s failed for user %s: %s", service, user.id, exc)
        return ExportResult(status=FAILED, service=service, total=len(track_ids))
