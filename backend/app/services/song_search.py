"""Finding a song to study without owning a playlist it is in.

Mimic's own collection is searched first: every song anyone has brought in, and the songs found
for made playlists, whose lyrics are already stored. When that gives little, the learner's own
music service is searched too (Apple Music and Spotify; a YouTube search costs too much of the
day's allowance), and lyrics for those songs are looked up when one is opened.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from sqlalchemy import Text, cast, func, or_, select
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.apple import developer_token
from app.db.models import AppleMusicCredential, DiscoveredSong, Playlist, PlaylistTrack, TrackLyrics, TrackTags, User
from app.db.session import async_session_factory
from app.services import apple_music
from app.services import playlist_generator as generator
from app.services.lrclib_api import create_lrclib_client
from app.services.song_discovery import REGIONS, SPOTIFY_API, _look_up, map_spotify_track
from app.services.youtube_music import _song_key

logger = logging.getLogger(__name__)

# Fewer results than this from Mimic's own collection and the music service is asked as well.
FEW_RESULTS = 5
SERVICE_RESULTS = 10
# Lyrics for this many of the service's results are looked up ahead of the learner's tap.
LOOK_UP_AHEAD = 6
FOUND_PREFIX = f"{generator.GENERATED_PREFIX}found."


@dataclass
class FoundSong:
    spotify_track_id: str
    name: str
    artists: list[str]
    album_name: str | None
    duration_ms: int | None
    # Lyrics in the study language are stored. False: not looked up yet.
    has_lyrics: bool = True
    # In one of the learner's playlists other than the one of found songs.
    in_library: bool = False
    # In the learner's playlist of found songs, where it can be taken out again.
    saved: bool = False
    # Whether the lyrics say when each line is sung, so the song can be played along. None
    # while that is not known (the lyrics have not been looked up yet).
    has_timings: bool | None = None


def _like(query: str) -> str:
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _usable_lyrics(language: str):
    return (
        TrackLyrics.status == "found",
        TrackLyrics.lyrics_body.is_not(None),
        func.lower(TrackLyrics.lyrics_language) == language,
    )


def rank(query: str, song: FoundSong) -> tuple[int, int, str]:
    """Best first: the title starts with what was typed, then holds it, then the artist does."""
    wanted = query.casefold()
    title = song.name.casefold()
    if title.startswith(wanted):
        place = 0
    elif wanted in title:
        place = 1
    else:
        place = 2
    return (place, 0 if song.in_library or song.saved else 1, title)


@dataclass
class Own:
    """The learner's songs: by id and by title and artist, and which are found songs."""

    ids: set[str]
    keys: set[tuple[str, str]]
    found_ids: set[str]
    found_keys: set[tuple[str, str]]

    def mark(self, song: "FoundSong") -> None:
        key = _song_key(song.name, song.artists)
        song.saved = song.spotify_track_id in self.found_ids or key in self.found_keys
        song.in_library = not song.saved and (song.spotify_track_id in self.ids or key in self.keys)


async def _own(session: AsyncSession, user: User) -> Own:
    rows = await session.execute(
        select(PlaylistTrack.spotify_track_id, PlaylistTrack.name, PlaylistTrack.artists, Playlist.spotify_id)
        .join(Playlist, Playlist.id == PlaylistTrack.playlist_id)
        .where(Playlist.user_id == user.id)
    )
    own = Own(set(), set(), set(), set())
    for track_id, name, artists, playlist_id in rows.all():
        found = (playlist_id or "").startswith(FOUND_PREFIX)
        (own.found_ids if found else own.ids).add(track_id)
        (own.found_keys if found else own.keys).add(_song_key(name, artists))
    return own


def _as_found(track, *, has_lyrics: bool = True) -> FoundSong:
    return FoundSong(
        spotify_track_id=track.spotify_track_id,
        name=track.name,
        artists=list(track.artists or []),
        album_name=track.album_name,
        duration_ms=track.duration_ms,
        has_lyrics=has_lyrics,
    )


async def search_collection(
    session: AsyncSession, user: User, language: str, query: str, limit: int
) -> list[FoundSong]:
    """Songs with lyrics in the language whose title or artist holds what was typed."""
    pattern = _like(query)
    songs: dict[tuple[str, str], FoundSong] = {}
    for model in (PlaylistTrack, DiscoveredSong):
        # The artists are kept as JSON, where letters outside ASCII are written as escapes;
        # read as JSONB they come back as themselves.
        artists = cast(cast(model.artists, JSONB), Text)
        rows = await session.execute(
            select(model)
            .join(TrackLyrics, TrackLyrics.spotify_track_id == model.spotify_track_id)
            .where(
                *_usable_lyrics(language),
                generator._playable(user, model.spotify_track_id),
                or_(model.name.ilike(pattern, escape="\\"), artists.ilike(pattern, escape="\\")),
            )
            .distinct(model.spotify_track_id)
            .order_by(model.spotify_track_id)
            .limit(limit * 4)
        )
        for track in rows.scalars().all():
            songs.setdefault(_song_key(track.name, track.artists), _as_found(track))
    own = await _own(session, user)
    for song in songs.values():
        own.mark(song)
    return sorted(songs.values(), key=lambda song: rank(query, song))[:limit]


async def _ask_service(session: AsyncSession, user: User, language: str, query: str) -> list[dict]:
    service = user.music_service
    async with httpx.AsyncClient(timeout=10.0) as client:
        if service == "spotify":
            from app.services.spotify_tokens import get_valid_spotify_access_token

            access_token = await get_valid_spotify_access_token(session, user.id)
            response = await client.get(
                f"{SPOTIFY_API}/search",
                params={"q": query, "type": "track", "limit": SERVICE_RESULTS},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            response.raise_for_status()
            items = ((response.json().get("tracks") or {}).get("items")) or []
            return [song for item in items if (song := map_spotify_track(item))]
        if service == "apple_music":
            # The learner's own country: what is found there can be played there.
            storefront = await session.scalar(
                select(AppleMusicCredential.storefront).where(AppleMusicCredential.user_id == user.id)
            )
            region = storefront or (REGIONS.get(language) or ("us",))[0]
            response = await client.get(
                f"{apple_music.APPLE_MUSIC_API}/v1/catalog/{region}/search",
                params={"term": query, "types": "songs", "limit": SERVICE_RESULTS},
                headers={"Authorization": f"Bearer {developer_token()}"},
            )
            response.raise_for_status()
            items = ((response.json().get("results") or {}).get("songs") or {}).get("data") or []
            return [song for item in items if (song := apple_music.map_song(item, storefront=region))]
    return []


async def search_service(session: AsyncSession, user: User, language: str, query: str) -> list[FoundSong]:
    """What the learner's music service finds, less the songs known to have no usable lyrics."""
    try:
        songs = await _ask_service(session, user, language, query)
    except (httpx.HTTPError, ValueError, RuntimeError) as exc:
        logger.warning("Song search on %s failed: %s", user.music_service, exc)
        return []
    unique = {song["spotify_track_id"]: song for song in songs}
    if not unique:
        return []
    for song in unique.values():
        await session.execute(
            insert(DiscoveredSong)
            .values(service=user.music_service, language=language, **song)
            .on_conflict_do_nothing(index_elements=["spotify_track_id"])
        )
    await session.commit()
    rows = await session.execute(
        select(TrackLyrics.spotify_track_id, TrackLyrics.status, func.lower(TrackLyrics.lyrics_language)).where(
            TrackLyrics.spotify_track_id.in_(unique)
        )
    )
    looked_up = {track_id: status == "found" and lyrics_language == language for track_id, status, lyrics_language in rows.all()}
    found: list[FoundSong] = []
    for track_id, song in unique.items():
        if looked_up.get(track_id) is False:
            continue  # no lyrics, or sung in another language
        found.append(
            FoundSong(
                spotify_track_id=track_id,
                name=song["name"],
                artists=list(song["artists"]),
                album_name=song.get("album_name"),
                duration_ms=song.get("duration_ms"),
                has_lyrics=track_id in looked_up,
            )
        )
    return found


async def mark_timed(session: AsyncSession, songs: list[FoundSong]) -> list[FoundSong]:
    """Say of each song with lyrics whether it can be played along, so the list can label the
    ones that are lyrics only."""
    from app.services.tracks import timed_track_ids

    with_lyrics = [song for song in songs if song.has_lyrics]
    timed = await timed_track_ids(session, [song.spotify_track_id for song in with_lyrics])
    for song in with_lyrics:
        song.has_timings = song.spotify_track_id in timed
    return songs


async def search(session: AsyncSession, user: User, language: str, query: str, limit: int) -> list[FoundSong]:
    found = await search_collection(session, user, language, query, limit)
    if len(found) < FEW_RESULTS and len(query) >= 2 and user.music_service in ("spotify", "apple_music"):
        own = await _own(session, user)
        seen = {_song_key(song.name, song.artists) for song in found}
        for song in await search_service(session, user, language, query):
            key = _song_key(song.name, song.artists)
            if key in seen:
                continue
            seen.add(key)
            own.mark(song)
            found.append(song)
    return found[:limit]


async def found_songs(session: AsyncSession, user: User, language: str) -> list[FoundSong]:
    """The songs the learner has kept from searching, newest first."""
    rows = await session.execute(
        select(PlaylistTrack)
        .join(Playlist, Playlist.id == PlaylistTrack.playlist_id)
        .where(Playlist.user_id == user.id, Playlist.spotify_id == f"{FOUND_PREFIX}{language}")
        .order_by(PlaylistTrack.position.desc())
    )
    songs = [_as_found(track) for track in rows.scalars().all()]
    for song in songs:
        song.saved = True
    return songs


# The kinds of music the popular songs can be narrowed to: the playlist maker's styles.
KINDS: tuple[str, ...] = tuple(
    tag for tag in generator.TAG_GROUPS[0][1] if tag not in (generator.POPULAR, "Classics", "Slow songs")
)
# With a kind picked, this many of the songs Mimic has are looked through for ones of that kind.
KIND_LOOKS_AT = 600
# Songs get their kinds from the language model, some with each look; the rest are done after
# the answer has gone out, in this many rounds at most.
LABEL_ROUNDS = 6
_labelling: set[tuple[str, str]] = set()


async def _of_kind(session: AsyncSession, songs: list[FoundSong], language: str, kind: str) -> list[FoundSong]:
    """The songs of one kind of music, by the tags the playlist maker gives songs."""
    pool = [
        generator.PoolSong(
            spotify_track_id=song.spotify_track_id,
            name=song.name,
            artists=song.artists,
            album_images=None,
            duration_ms=song.duration_ms,
            popularity=0,
            words=0,
        )
        for song in songs
    ]
    await generator.attach_tags(session, pool, language)
    fits = {song.spotify_track_id for song in pool if kind in song.tags}
    return [song for song in songs if song.spotify_track_id in fits]


async def popular(
    session: AsyncSession, user: User, language: str, limit: int, kind: str | None = None
) -> list[FoundSong]:
    """Songs to start from: the ones most learners have, then what the charts brought. Never
    a song the learner already has in a playlist. With a kind of music, only songs of that kind."""
    found = await _popular(session, user, language, max(limit * SPREAD_LOOKS_AT, KIND_LOOKS_AT if kind else 0))
    if kind:
        found = await _of_kind(session, found, language, kind)
    return spread_artists(found, limit)


# A list of popular songs holds this many by one artist, while there are others to show.
ARTIST_SHARE = 2
SPREAD_LOOKS_AT = 5


def _artist_key(song: FoundSong) -> str:
    return (song.artists[0] if song.artists else "").casefold().strip()


def spread_artists(songs: list[FoundSong], limit: int, share: int = ARTIST_SHARE) -> list[FoundSong]:
    """The first songs of the list with no artist taking it over: two each, in the order they
    came, and more of an artist only where the list would otherwise fall short."""
    chosen: list[FoundSong] = []
    waiting = list(songs)
    while waiting and len(chosen) < limit:
        taken: dict[str, int] = {}
        passed: list[FoundSong] = []
        for song in waiting:
            artist = _artist_key(song)
            if len(chosen) < limit and taken.get(artist, 0) < share:
                taken[artist] = taken.get(artist, 0) + 1
                chosen.append(song)
            else:
                passed.append(song)
        waiting = passed
    return chosen


ARTIST_SONGS = 100


async def by_artist(session: AsyncSession, user: User, language: str, artist: str) -> list[FoundSong]:
    """An artist's songs: the ones with lyrics in the language that Mimic knows, then what the
    learner's music service finds under the name. By title."""
    wanted = artist.casefold().strip()

    def theirs(song: FoundSong) -> bool:
        return any(name.casefold().strip() == wanted for name in song.artists)

    found = [song for song in await search_collection(session, user, language, artist, ARTIST_SONGS) if theirs(song)]
    if user.music_service in ("spotify", "apple_music"):
        own = await _own(session, user)
        seen = {_song_key(song.name, song.artists) for song in found}
        for song in await search_service(session, user, language, artist):
            key = _song_key(song.name, song.artists)
            if key in seen or not theirs(song):
                continue
            seen.add(key)
            own.mark(song)
            found.append(song)
    return sorted(found, key=lambda song: song.name.casefold())


async def label_ahead(user_id, language: str) -> None:
    """Give the songs a kind can be picked from their kinds, after the answer has gone out, so
    the next pick finds more of them."""
    key = (str(user_id), language)
    if key in _labelling:
        return
    _labelling.add(key)
    try:
        async with async_session_factory() as session:
            user = await session.get(User, user_id)
            if user is None:
                return
            songs = await _popular(session, user, language, KIND_LOOKS_AT)
            before = None
            for _ in range(LABEL_ROUNDS):
                ids = [song.spotify_track_id for song in songs]
                rows = await session.execute(
                    select(TrackTags.spotify_track_id).where(TrackTags.spotify_track_id.in_(ids))
                )
                done = {track_id for (track_id,) in rows.all()}
                songs = [song for song in songs if song.spotify_track_id not in done]
                if not songs or len(songs) == before:
                    return  # all have their kinds, or the model is not answering
                before = len(songs)
                await _of_kind(session, songs, language, "")
    except Exception:
        logger.exception("Labelling songs by kind failed for %s", language)
    finally:
        _labelling.discard(key)


async def _popular(session: AsyncSession, user: User, language: str, wanted: int) -> list[FoundSong]:
    own = await _own(session, user)
    songs: dict[tuple[str, str], FoundSong] = {}

    def add(track) -> None:
        key = _song_key(track.name, track.artists)
        if track.spotify_track_id in own.found_ids or key in own.found_keys:
            return  # shown with the learner's found songs instead
        if track.spotify_track_id in own.ids or key in own.keys:
            return  # the learner's own songs are never offered, also under another id
        songs.setdefault(key, _as_found(track))

    held = func.count(func.distinct(PlaylistTrack.playlist_id))

    async def held_most(condition) -> None:
        ranked = await session.execute(
            select(PlaylistTrack.spotify_track_id)
            .join(TrackLyrics, TrackLyrics.spotify_track_id == PlaylistTrack.spotify_track_id)
            .where(*_usable_lyrics(language), generator._playable(user), condition)
            .group_by(PlaylistTrack.spotify_track_id)
            .order_by(held.desc(), PlaylistTrack.spotify_track_id)
            .limit(wanted * 3)
        )
        order = [track_id for (track_id,) in ranked.all()]
        if not order:
            return
        rows = await session.execute(
            select(PlaylistTrack)
            .where(PlaylistTrack.spotify_track_id.in_(order))
            .distinct(PlaylistTrack.spotify_track_id)
            .order_by(PlaylistTrack.spotify_track_id)
        )
        by_id = {track.spotify_track_id: track for track in rows.scalars().all()}
        for track_id in order:
            if track_id in by_id:
                add(by_id[track_id])

    # The learner's own songs are left out where the songs are counted. Left out afterwards, a
    # learner who already has the most widely held songs was shown none at all.
    theirs = sorted(own.ids | own.found_ids) or [""]
    await held_most(PlaylistTrack.spotify_track_id.not_in(theirs))
    if len(songs) < wanted:
        rows = await session.execute(
            select(DiscoveredSong)
            .join(TrackLyrics, TrackLyrics.spotify_track_id == DiscoveredSong.spotify_track_id)
            .where(
                *_usable_lyrics(language),
                generator._playable(user, DiscoveredSong.spotify_track_id),
                DiscoveredSong.spotify_track_id.not_in(theirs),
            )
            .order_by(DiscoveredSong.discovered_at, DiscoveredSong.spotify_track_id)
            .limit(wanted * 3)
        )
        for track in rows.scalars().all():
            add(track)
    return list(songs.values())[:wanted]


async def _known_song(session: AsyncSession, track_id: str):
    """The stored song under this id: anybody's playlist track, or one found on a service."""
    track = await session.scalar(
        select(PlaylistTrack).where(PlaylistTrack.spotify_track_id == track_id).limit(1)
    )
    return track or await session.get(DiscoveredSong, track_id)


async def prepare(session: AsyncSession, language: str, track_id: str) -> str:
    """Make sure the song's lyrics have been looked up.

    Returns "ready", "no_lyrics", "other_language", "unknown_song", or "try_again" when the
    lyrics source could not be asked.
    """
    from app.services.lyrics import _apply_fetched_lyrics, _primary_artist

    lyrics = await session.scalar(select(TrackLyrics).where(TrackLyrics.spotify_track_id == track_id))
    if lyrics is None:
        song = await _known_song(session, track_id)
        if song is None:
            return "unknown_song"
        async with create_lrclib_client() as client:
            fetched = await _look_up(client, song)
        if fetched is None:
            return "try_again"
        await _apply_fetched_lyrics(
            session,
            spotify_track_id=track_id,
            track_name=song.name,
            artist_name=_primary_artist(list(song.artists or [])),
            fetched=fetched,
            synced_at=datetime.now(UTC),
        )
        await session.commit()
        lyrics = await session.scalar(select(TrackLyrics).where(TrackLyrics.spotify_track_id == track_id))
    if lyrics is None or lyrics.status != "found" or not lyrics.lyrics_body:
        return "no_lyrics"
    if (lyrics.lyrics_language or "").lower() != language:
        return "other_language"
    return "ready"


async def look_up_ahead(language: str, track_ids: list[str]) -> None:
    """In the background: lyrics for the songs a search just showed, so opening one is quick."""
    try:
        async with async_session_factory() as session:
            for track_id in track_ids[:LOOK_UP_AHEAD]:
                if await prepare(session, language, track_id) == "try_again":
                    break
                await asyncio.sleep(0)
    except Exception:
        logger.exception("Looking up lyrics ahead of a search tap failed")


async def save_song(session: AsyncSession, user: User, language: str, track_id: str) -> Playlist | None:
    """Keep a found song: it goes into the learner's playlist of found songs for the language.

    None when the song is not known. Saving one that is already there changes nothing.
    """
    from app.services.playlists import _COPIED_TRACK_FIELDS

    song = await _known_song(session, track_id)
    if song is None:
        return None
    spotify_id = f"{FOUND_PREFIX}{language}"
    playlist = await session.scalar(
        select(Playlist).where(Playlist.user_id == user.id, Playlist.spotify_id == spotify_id)
    )
    now = datetime.now(UTC)
    if playlist is None:
        playlist = Playlist(
            user_id=user.id,
            spotify_id=spotify_id,
            name=(await generator.unused_name(session, user.id, f"Found {generator.language_name(language)} songs"))[:512],
            description="Songs you found by searching in Mimic",
            image_url=None,
            track_count=0,
            synced_at=now,
        )
        session.add(playlist)
        await session.flush()
    held = await session.execute(
        select(PlaylistTrack.spotify_track_id, PlaylistTrack.position).where(PlaylistTrack.playlist_id == playlist.id)
    )
    positions = {held_id: position for held_id, position in held.all()}
    if track_id not in positions:
        copied = [name for name in _COPIED_TRACK_FIELDS if name not in ("position", "added_at")]
        session.add(
            PlaylistTrack(
                playlist_id=playlist.id,
                position=max(positions.values(), default=-1) + 1,
                added_at=now,
                **{name: getattr(song, name) for name in copied},
            )
        )
        playlist.track_count = len(positions) + 1
        playlist.synced_at = now
    await session.commit()
    return playlist


async def remove_song(session: AsyncSession, user: User, language: str, track_id: str) -> bool:
    """Take a song out of the learner's playlist of found songs. False when it was not in it.

    The playlist goes too once its last song is taken out.
    """
    playlist = await session.scalar(
        select(Playlist).where(Playlist.user_id == user.id, Playlist.spotify_id == f"{FOUND_PREFIX}{language}")
    )
    if playlist is None:
        return False
    rows = await session.execute(select(PlaylistTrack).where(PlaylistTrack.playlist_id == playlist.id))
    tracks = list(rows.scalars().all())
    mine = [track for track in tracks if track.spotify_track_id == track_id]
    if not mine:
        return False
    for track in mine:
        await session.delete(track)
    left = len(tracks) - len(mine)
    if left:
        playlist.track_count = left
        playlist.synced_at = datetime.now(UTC)
    else:
        await session.flush()
        await session.delete(playlist)
    await session.commit()
    return True
