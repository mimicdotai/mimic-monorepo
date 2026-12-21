import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Playlist, PlaylistTrack, TrackLyrics


@dataclass
class UserTrackWithLyrics:
    spotify_track_id: str
    name: str
    artists: list[str]
    album_name: str | None
    duration_ms: int | None
    spotify_uri: str | None
    lyrics_body: str
    lyrics_language: str | None
    lyrics_provider: str
    lyrics_synced_at: datetime | None


@dataclass
class PlaylistTrackWithLyrics:
    id: uuid.UUID
    spotify_track_id: str
    name: str
    artists: list[str]
    album_name: str | None
    duration_ms: int | None
    spotify_uri: str | None
    position: int
    added_at: datetime | None
    lyrics_body: str
    lyrics_language: str | None
    lyrics_provider: str
    lyrics_synced_at: datetime | None


def _lyrics_filters(language: str):
    return (
        TrackLyrics.status == "found",
        TrackLyrics.lyrics_body.is_not(None),
        func.lower(TrackLyrics.lyrics_language) == language.lower(),
    )


def _map_user_track(playlist_track: PlaylistTrack, track_lyrics: TrackLyrics) -> UserTrackWithLyrics:
    return UserTrackWithLyrics(
        spotify_track_id=playlist_track.spotify_track_id,
        name=playlist_track.name,
        artists=playlist_track.artists,
        album_name=playlist_track.album_name,
        duration_ms=playlist_track.duration_ms,
        spotify_uri=playlist_track.spotify_uri,
        lyrics_body=track_lyrics.lyrics_body or "",
        lyrics_language=track_lyrics.lyrics_language,
        lyrics_provider=track_lyrics.lyrics_provider,
        lyrics_synced_at=track_lyrics.synced_at,
    )


def _map_playlist_track(playlist_track: PlaylistTrack, track_lyrics: TrackLyrics) -> PlaylistTrackWithLyrics:
    return PlaylistTrackWithLyrics(
        id=playlist_track.id,
        spotify_track_id=playlist_track.spotify_track_id,
        name=playlist_track.name,
        artists=playlist_track.artists,
        album_name=playlist_track.album_name,
        duration_ms=playlist_track.duration_ms,
        spotify_uri=playlist_track.spotify_uri,
        position=playlist_track.position,
        added_at=playlist_track.added_at,
        lyrics_body=track_lyrics.lyrics_body or "",
        lyrics_language=track_lyrics.lyrics_language,
        lyrics_provider=track_lyrics.lyrics_provider,
        lyrics_synced_at=track_lyrics.synced_at,
    )


async def list_user_tracks_with_lyrics(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    language: str,
) -> list[UserTrackWithLyrics]:
    status_filter, body_filter, language_filter = _lyrics_filters(language)
    stmt = (
        select(PlaylistTrack, TrackLyrics)
        .join(Playlist, Playlist.id == PlaylistTrack.playlist_id)
        .join(TrackLyrics, TrackLyrics.spotify_track_id == PlaylistTrack.spotify_track_id)
        .where(Playlist.user_id == user_id)
        .where(status_filter)
        .where(body_filter)
        .where(language_filter)
        .order_by(PlaylistTrack.name.asc(), PlaylistTrack.spotify_track_id.asc())
    )

    result = await session.execute(stmt)

    tracks: dict[str, UserTrackWithLyrics] = {}
    for playlist_track, track_lyrics in result.all():
        if playlist_track.spotify_track_id in tracks:
            continue
        tracks[playlist_track.spotify_track_id] = _map_user_track(playlist_track, track_lyrics)

    return list(tracks.values())


async def list_playlist_tracks_with_lyrics(
    session: AsyncSession,
    playlist_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    language: str,
) -> list[PlaylistTrackWithLyrics]:
    status_filter, body_filter, language_filter = _lyrics_filters(language)
    stmt = (
        select(PlaylistTrack, TrackLyrics)
        .join(Playlist, Playlist.id == PlaylistTrack.playlist_id)
        .join(TrackLyrics, TrackLyrics.spotify_track_id == PlaylistTrack.spotify_track_id)
        .where(Playlist.id == playlist_id)
        .where(Playlist.user_id == user_id)
        .where(status_filter)
        .where(body_filter)
        .where(language_filter)
        .order_by(PlaylistTrack.position.asc())
    )

    result = await session.execute(stmt)
    return [_map_playlist_track(playlist_track, track_lyrics) for playlist_track, track_lyrics in result.all()]


async def timed_track_ids(session: AsyncSession, track_ids: list[str]) -> set[str]:
    """Which of these songs have lyrics that say when each line is sung.

    Only those can be played along line by line; the others are lyrics to read. Asked for a
    whole list at once, so a list of songs can say which is which before one is opened.
    """
    wanted = list(dict.fromkeys(track_ids))
    if not wanted:
        return set()
    rows = await session.execute(
        select(TrackLyrics.spotify_track_id).where(
            TrackLyrics.spotify_track_id.in_(wanted),
            # A time stamp looks like "[01:23.45]"; the lyrics are only read in full when shown.
            TrackLyrics.synced_lyrics.like("%[%:%]%"),
        )
    )
    return set(rows.scalars().all())
