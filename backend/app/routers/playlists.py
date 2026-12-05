import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.db.models import Playlist, PlaylistTrack, User
from app.db.session import get_session
from app.services.lyrics import (
    playlist_tracks_without_lyrics,
    sync_playlist_lyrics_task,
    sync_user_lyrics_task,
)
from app.services.playlists import (
    _borrow_playlist_tracks,
    sync_user_playlists,
    sync_user_playlists_task,
)
from app.services.spotify_tokens import get_valid_spotify_access_token
from app.services.song_knowledge import count_known, learner_card_words, song_words
from app.services.starter_playlists import (
    fetch_starter_playlist,
    follow_playlist,
    starter_cover_url,
    starter_playlist_id,
    starter_youtube_playlist_id,
)
from app.services.youtube_music import YouTubeError, add_public_playlist, fetch_public_playlist
from app.services.spotify_api import SpotifyApiError
from app.services.tracks import list_playlist_tracks_with_lyrics

router = APIRouter(prefix="/playlists", tags=["playlists"])
logger = logging.getLogger(__name__)


class PlaylistTrackResponse(BaseModel):
    id: uuid.UUID
    spotify_track_id: str
    name: str
    artists: list[str]
    album_name: str | None = None
    duration_ms: int | None = None
    spotify_uri: str | None = None
    position: int
    added_at: datetime | None = None
    lyrics_language: str | None = None
    # How many different meaningful words the song has, and how many the learner has a card for.
    words_total: int = 0
    words_known: int = 0


class PlaylistResponse(BaseModel):
    id: uuid.UUID
    spotify_id: str
    name: str
    description: str | None = None
    spotify_uri: str | None = None
    public: bool
    collaborative: bool
    track_count: int
    image_url: str | None = None
    synced_at: datetime | None = None


class TrackWithoutLyrics(BaseModel):
    name: str
    artists: list[str] = []
    # "pending" (still being looked up), "not_found", "instrumental" or "other_language".
    reason: str


class PlaylistDetailResponse(PlaylistResponse):
    preferred_language: str | None = None
    tracks: list[PlaylistTrackResponse]
    # Songs of the playlist that are not in ``tracks``, with the reason, so an empty or
    # short list can be explained.
    tracks_without_lyrics: list[TrackWithoutLyrics] = []
    lyrics_pending: int = 0


class SkippedPlaylist(BaseModel):
    spotify_id: str
    name: str
    reason: str


class SyncResponse(BaseModel):
    playlists_synced: int
    tracks_synced: int
    playlists_removed: int
    playlists_skipped: int
    skipped_playlists: list[SkippedPlaylist]
    synced_at: str


@router.get("", response_model=list[PlaylistResponse])
async def list_playlists(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    result = await session.execute(
        select(Playlist)
        .where(Playlist.user_id == current_user.id)
        .order_by(Playlist.name.asc())
    )
    playlists = [PlaylistResponse.model_validate(playlist, from_attributes=True) for playlist in result.scalars().all()]
    for playlist in playlists:
        # A YouTube starter playlist shows Mimic's own cover, not its first video's thumbnail.
        playlist.image_url = starter_cover_url(playlist.spotify_id) or playlist.image_url
    return playlists


class StarterTrack(BaseModel):
    name: str
    artists: list[str] = []
    image_url: str | None = None


class StarterPlaylistResponse(BaseModel):
    available: bool
    spotify_id: str | None = None
    name: str | None = None
    description: str | None = None
    image_url: str | None = None
    saves: int | None = None
    track_count: int | None = None
    tracks: list[StarterTrack] = []


class StarterPlaylistSaveResponse(BaseModel):
    saved: bool
    tracks_synced: int


STARTER_PREVIEW_TRACKS = 8


async def _stored_starter_tracks(session: AsyncSession, spotify_id: str) -> list[StarterTrack]:
    """The songs of the most complete synced copy of a playlist, in playlist order."""
    source_id = await session.scalar(
        select(Playlist.id)
        .where(Playlist.spotify_id == spotify_id, Playlist.track_count > 0)
        .order_by(Playlist.track_count.desc())
        .limit(1)
    )
    if source_id is None:
        return []
    rows = await session.execute(
        select(PlaylistTrack).where(PlaylistTrack.playlist_id == source_id).order_by(PlaylistTrack.position)
    )
    tracks: list[StarterTrack] = []
    for track in rows.scalars().all():
        images = [image for image in (track.album_images or []) if isinstance(image, dict) and image.get("url")]
        tracks.append(
            StarterTrack(
                name=track.name,
                artists=list(track.artists or []),
                # The last image is the smallest, which is all a list row needs.
                image_url=images[-1]["url"] if images else None,
            )
        )
    return tracks


async def _youtube_starter_playlist(session: AsyncSession, user: User) -> StarterPlaylistResponse:
    """The starter playlist for someone on YouTube Music, read from YouTube with their sign-in."""
    youtube_id = starter_youtube_playlist_id(user.preferred_language)
    if youtube_id is None:
        return StarterPlaylistResponse(available=False)
    try:
        playlist = await fetch_public_playlist(session, user.id, youtube_id)
    except (ValueError, YouTubeError, httpx.HTTPError) as exc:
        # A suggestion that cannot be shown must never block onboarding.
        logger.warning("YouTube starter playlist %s unavailable: %s", youtube_id, exc)
        return StarterPlaylistResponse(available=False)
    if playlist is None or not playlist["songs"]:
        return StarterPlaylistResponse(available=False)
    songs = playlist["songs"]
    cover = starter_cover_url(f"yt.{youtube_id}") or (songs[0]["album_images"] or [{}])[0].get("url")
    return StarterPlaylistResponse(
        available=True,
        spotify_id=f"yt.{youtube_id}",
        name=playlist["name"],
        description=playlist["description"],
        image_url=cover,
        track_count=len(songs),
        tracks=[
            StarterTrack(
                name=song["name"],
                artists=song["artists"],
                image_url=(song["album_images"] or [{}])[-1].get("url"),
            )
            for song in songs[:STARTER_PREVIEW_TRACKS]
        ],
    )


async def _starter_source(session: AsyncSession, spotify_id: str) -> Playlist | None:
    """The most complete copy of a starter playlist that any account has synced."""
    return await session.scalar(
        select(Playlist)
        .where(Playlist.spotify_id == spotify_id, Playlist.track_count > 0)
        .order_by(Playlist.track_count.desc())
        .limit(1)
    )


async def _stored_starter_playlist(session: AsyncSession, spotify_id: str) -> StarterPlaylistResponse:
    """The starter playlist for an account without Spotify, read from what Mimic already holds."""
    source = await _starter_source(session, spotify_id)
    if source is None:
        return StarterPlaylistResponse(available=False)
    stored = await _stored_starter_tracks(session, spotify_id)
    return StarterPlaylistResponse(
        available=True,
        spotify_id=spotify_id,
        name=source.name,
        description=source.description,
        image_url=source.image_url,
        track_count=len(stored) or None,
        tracks=stored[:STARTER_PREVIEW_TRACKS],
    )


async def _copy_starter_playlist(session: AsyncSession, user: User, spotify_id: str) -> int:
    """Add the starter playlist to an account that has no Spotify library to follow it in."""
    source = await _starter_source(session, spotify_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Starter playlist is not available")
    playlist = await session.scalar(
        select(Playlist).where(Playlist.user_id == user.id, Playlist.spotify_id == spotify_id)
    )
    if playlist is None:
        playlist = Playlist(user_id=user.id, spotify_id=spotify_id, name=source.name)
        session.add(playlist)
    playlist.name = source.name
    playlist.description = source.description
    playlist.image_url = source.image_url
    playlist.spotify_uri = source.spotify_uri
    playlist.owner_spotify_id = source.owner_spotify_id
    playlist.synced_at = datetime.now(UTC)
    await session.flush()
    copied = await _borrow_playlist_tracks(session, playlist, {"id": spotify_id})
    await session.commit()
    return copied or 0


@router.get("/starter", response_model=StarterPlaylistResponse)
async def get_starter_playlist(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    """The playlist suggested during onboarding for the user's study language, if one is set up."""
    if current_user.music_service == "youtube_music":
        return await _youtube_starter_playlist(session, current_user)
    spotify_id = starter_playlist_id(current_user.preferred_language)
    if spotify_id is None:
        return StarterPlaylistResponse(available=False)
    if current_user.spotify_id is None:
        return await _stored_starter_playlist(session, spotify_id)
    try:
        access_token = await get_valid_spotify_access_token(session, current_user.id)
        playlist = await fetch_starter_playlist(access_token, spotify_id)
    except (ValueError, SpotifyApiError) as exc:
        # A suggestion that cannot be shown must never block onboarding.
        logger.warning("Starter playlist %s unavailable: %s", spotify_id, exc)
        return StarterPlaylistResponse(available=False)
    tracks = [StarterTrack(**track) for track in playlist.tracks]
    track_count = playlist.track_count
    if not tracks:
        # Spotify only lists a playlist's songs for its owner; use a copy Mimic already synced.
        stored = await _stored_starter_tracks(session, playlist.spotify_id)
        tracks = stored[:STARTER_PREVIEW_TRACKS]
        track_count = track_count or len(stored) or None
    return StarterPlaylistResponse(
        available=True,
        spotify_id=playlist.spotify_id,
        name=playlist.name,
        description=playlist.description,
        image_url=playlist.image_url,
        saves=playlist.saves,
        track_count=track_count,
        tracks=tracks,
    )


@router.post("/starter/save", response_model=StarterPlaylistSaveResponse)
async def save_starter_playlist(
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    """Save the starter playlist to the user's Spotify library and bring its songs into Mimic."""
    if current_user.music_service == "youtube_music":
        youtube_id = starter_youtube_playlist_id(current_user.preferred_language)
        if youtube_id is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No starter playlist for this language")
        try:
            added = await add_public_playlist(session, current_user.id, youtube_id)
            # An account made before YouTube starter playlists existed was given a copy of the
            # Spotify one, whose songs it cannot play. The YouTube one takes its place.
            old_spotify_starter = starter_playlist_id(current_user.preferred_language)
            if old_spotify_starter:
                await session.execute(
                    delete(Playlist).where(
                        Playlist.user_id == current_user.id,
                        Playlist.spotify_id == old_spotify_starter,
                    )
                )
                await session.commit()
        except (ValueError, YouTubeError, httpx.HTTPError) as exc:
            logger.warning("Could not add YouTube starter playlist %s: %s", youtube_id, exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="YouTube could not provide the playlist",
            ) from exc
        background_tasks.add_task(sync_user_lyrics_task, current_user.id)
        return StarterPlaylistSaveResponse(saved=True, tracks_synced=added)
    spotify_id = starter_playlist_id(current_user.preferred_language)
    if spotify_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No starter playlist for this language")
    if current_user.spotify_id is None:
        copied = await _copy_starter_playlist(session, current_user, spotify_id)
        background_tasks.add_task(sync_user_lyrics_task, current_user.id)
        return StarterPlaylistSaveResponse(saved=True, tracks_synced=copied)
    try:
        access_token = await get_valid_spotify_access_token(session, current_user.id)
        await follow_playlist(access_token, spotify_id)
        result = await sync_user_playlists(session, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except SpotifyApiError as exc:
        if exc.status_code in {401, 403}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Spotify did not allow saving the playlist. Log out and log in again to grant permission.",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Spotify could not save the playlist",
        ) from exc

    # Lyrics take a while; fetch them after answering.
    background_tasks.add_task(sync_user_lyrics_task, current_user.id)
    return StarterPlaylistSaveResponse(saved=True, tracks_synced=int(result.get("tracks_synced", 0)))


@router.get("/{playlist_id}", response_model=PlaylistDetailResponse)
async def get_playlist(
    playlist_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    result = await session.execute(
        select(Playlist).where(Playlist.id == playlist_id, Playlist.user_id == current_user.id)
    )
    playlist = result.scalar_one_or_none()
    if playlist is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Playlist not found")

    tracks: list[PlaylistTrackResponse] = []
    if current_user.preferred_language:
        filtered = await list_playlist_tracks_with_lyrics(
            session,
            playlist_id,
            current_user.id,
            language=current_user.preferred_language,
        )
        language = current_user.preferred_language.strip().lower()
        card_words = await learner_card_words(session, current_user.id, language)
        vocabulary = {track.id: song_words(track.lyrics_body or "", language) for track in filtered}
        tracks = [
            PlaylistTrackResponse(
                words_total=len(vocabulary[track.id]),
                words_known=count_known(vocabulary[track.id], card_words),
                id=track.id,
                spotify_track_id=track.spotify_track_id,
                name=track.name,
                artists=track.artists,
                album_name=track.album_name,
                duration_ms=track.duration_ms,
                spotify_uri=track.spotify_uri,
                position=track.position,
                added_at=track.added_at,
                lyrics_language=track.lyrics_language,
            )
            for track in filtered
        ]

    missing, pending = await playlist_tracks_without_lyrics(
        session, playlist_id, language=current_user.preferred_language
    )
    if pending:
        # Lyrics for the playlist being looked at go first, ahead of the rest of the library.
        background_tasks.add_task(sync_playlist_lyrics_task, current_user.id, playlist_id)

    return PlaylistDetailResponse(
        id=playlist.id,
        spotify_id=playlist.spotify_id,
        name=playlist.name,
        description=playlist.description,
        spotify_uri=playlist.spotify_uri,
        public=playlist.public,
        collaborative=playlist.collaborative,
        track_count=len(tracks),
        image_url=starter_cover_url(playlist.spotify_id) or playlist.image_url,
        synced_at=playlist.synced_at,
        preferred_language=current_user.preferred_language,
        tracks=tracks,
        tracks_without_lyrics=[TrackWithoutLyrics(**song) for song in missing],
        lyrics_pending=pending,
    )


@router.post("/sync", response_model=SyncResponse)
async def sync_playlists(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    try:
        logger.info("Manual playlist sync requested by user %s", current_user.id)
        return await sync_user_playlists(session, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except SpotifyApiError as exc:
        if exc.status_code == 403:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Spotify denied access. Re-authorize at /auth/spotify/login?consent=true "
                    "to grant playlist permissions."
                ),
            )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Spotify request failed: {exc.message}",
        )


@router.post("/sync/background", status_code=status.HTTP_202_ACCEPTED)
async def sync_playlists_background(
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
):
    logger.info("Background playlist sync requested by user %s", current_user.id)
    background_tasks.add_task(sync_user_playlists_task, current_user.id)
    return {"status": "sync_started"}
