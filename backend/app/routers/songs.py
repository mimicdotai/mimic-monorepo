"""Finding a song to study: search, and popular songs for someone with nothing to open yet."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.db.models import User
from app.db.session import get_session
from app.services import song_discovery, song_search

router = APIRouter(prefix="/songs", tags=["songs"])

# Fewer popular songs than this and the charts are read in the background for next time.
FEW_POPULAR = 30


class SongResponse(BaseModel):
    spotify_track_id: str
    name: str
    artists: list[str]
    album_name: str | None = None
    duration_ms: int | None = None
    has_lyrics: bool = True
    in_library: bool = False
    saved: bool = False
    # False: the song has lyrics to read but cannot be played along. None: not known yet.
    has_timings: bool | None = None


class SongsResponse(BaseModel):
    language: str
    songs: list[SongResponse]
    # With the popular songs: the ones the learner has kept from searching.
    found: list[SongResponse] = []
    # With the popular songs: the kinds of music the list can be narrowed to.
    kinds: list[str] = []


class PrepareResponse(BaseModel):
    status: Literal["ready", "no_lyrics", "other_language", "unknown_song", "try_again"]


class SaveSongResponse(BaseModel):
    playlist_id: uuid.UUID
    playlist_name: str


def _study_language(user: User) -> str:
    language = (user.preferred_language or "").strip().lower()
    if not language:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Pick a language to study first")
    return language


def _response(language: str, songs: list[song_search.FoundSong]) -> SongsResponse:
    return SongsResponse(language=language, songs=[SongResponse(**vars(song)) for song in songs])


@router.get("/search", response_model=SongsResponse)
async def search_songs(
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    q: Annotated[str, Query(max_length=100)] = "",
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
):
    """Songs in the study language whose title or artist holds what was typed."""
    language = _study_language(current_user)
    query = " ".join(q.split())
    if not query:
        return SongsResponse(language=language, songs=[])
    songs = await song_search.mark_timed(
        session, await song_search.search(session, current_user, language, query, limit)
    )
    unchecked = [song.spotify_track_id for song in songs if not song.has_lyrics]
    if unchecked:
        background_tasks.add_task(song_search.look_up_ahead, language, unchecked)
    return _response(language, songs)


@router.get("/popular", response_model=SongsResponse)
async def popular_songs(
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=50)] = 30,
    kind: Annotated[str | None, Query(max_length=40)] = None,
):
    """Songs with lyrics in the study language that the learner does not have; of one kind of music if asked."""
    language = _study_language(current_user)
    kind = kind if kind in song_search.KINDS else None
    songs = await song_search.mark_timed(
        session, await song_search.popular(session, current_user, language, limit, kind)
    )
    if kind:
        background_tasks.add_task(song_search.label_ahead, current_user.id, language)
    if not kind and len(songs) < FEW_POPULAR:
        background_tasks.add_task(song_discovery.discover_task, current_user.id, language)
    response = _response(language, songs)
    kept = await song_search.mark_timed(
        session, await song_search.found_songs(session, current_user, language)
    )
    response.found = [SongResponse(**vars(song)) for song in kept]
    response.kinds = list(song_search.KINDS)
    return response


@router.get("/artist", response_model=SongsResponse)
async def artist_songs(
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    name: Annotated[str, Query(min_length=1, max_length=200)],
):
    """An artist's songs in the study language."""
    language = _study_language(current_user)
    songs = await song_search.mark_timed(
        session, await song_search.by_artist(session, current_user, language, " ".join(name.split()))
    )
    unchecked = [song.spotify_track_id for song in songs if not song.has_lyrics]
    if unchecked:
        background_tasks.add_task(song_search.look_up_ahead, language, unchecked)
    return _response(language, songs)


@router.post("/{spotify_track_id}/prepare", response_model=PrepareResponse)
async def prepare_song(
    spotify_track_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    """Look the song's lyrics up if that was not done yet, and say whether it can be studied."""
    language = _study_language(current_user)
    return PrepareResponse(status=await song_search.prepare(session, language, spotify_track_id))


@router.post("/{spotify_track_id}/save", response_model=SaveSongResponse)
async def save_song(
    spotify_track_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    """Keep a found song in the learner's playlist of found songs."""
    language = _study_language(current_user)
    playlist = await song_search.save_song(session, current_user, language, spotify_track_id)
    if playlist is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Song not found")
    return SaveSongResponse(playlist_id=playlist.id, playlist_name=playlist.name)


@router.delete("/{spotify_track_id}/save", status_code=status.HTTP_204_NO_CONTENT)
async def remove_saved_song(
    spotify_track_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    """Take a song out of the learner's playlist of found songs."""
    language = _study_language(current_user)
    await song_search.remove_song(session, current_user, language, spotify_track_id)
