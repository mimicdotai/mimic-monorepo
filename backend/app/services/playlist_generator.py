"""Build a playlist for a learner from the tags, level and length they pick.

Mimic has no catalogue of all music. The songs come from what it already holds: every song
with lyrics in the study language that anyone has synced and that the learner's music service
can play. What kind of song each one is (style, mood, era) is worked out once by the language
model and kept in track_tags. How hard a song is comes from how many different words it has.
"""

import asyncio
import logging
import random
import uuid
from dataclasses import dataclass, field

from sqlalchemy import and_, func, not_, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.data.supported_languages import SUPPORTED_LANGUAGES
from app.db.models import DiscoveredSong, Playlist, PlaylistTrack, TrackLink, TrackLyrics, TrackTags, User
from app.services.openai_client import OpenAIError, generate_song_tags
from app.services.song_knowledge import song_words

logger = logging.getLogger(__name__)

# Playlists made here are stored under this prefix, so no library sync mistakes them for
# a playlist that was removed from the music service.
GENERATED_PREFIX = "mimic."

SHORT_SONGS = "Short songs"
POPULAR = "Popular"
SHORT_SONG_MS = 3 * 60 * 1000

TAG_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Music you like",
        (
            POPULAR, "Pop", "Rock", "Indie", "Rap", "Hip-hop", "R&B", "Electronic", "Dance",
            "Metal", "Punk", "Jazz", "Reggae", "Country", "Folk", "Singer-songwriter",
            "Classics", "Slow songs",
        ),
    ),
    ("Mood", ("Happy", "Sad", "Love songs", "Chill", "Party", "Workout")),
    ("Era", ("New releases", "2010s", "2000s", "90s", "Oldies")),
    ("Good for learning", ("Easy to sing along", "Clear vocals", SHORT_SONGS)),
)
LEVELS: tuple[tuple[str, str, str], ...] = (
    ("new", "New", "Songs with few different words."),
    ("some", "Some", "A mix of easy songs and a few that stretch you."),
    ("good", "Comfortable", "Songs with many different words."),
)
# Where in the pool, from fewest words (0) to most (1), each level looks first.
_LEVEL_TARGET = {"new": 1 / 6, "some": 1 / 2, "good": 5 / 6}

MIN_SONGS = 5
MAX_SONGS = 40
DEFAULT_SONGS = 15
POOL_LIMIT = 400
MAX_PER_ARTIST = 2
# Songs sent to the language model in one request, and how many requests one build may make.
TAG_BATCH = 30
TAG_BATCHES = 3
TAG_TIMEOUT_SECONDS = 25.0
MAX_GENERATED_PLAYLISTS = 20


def tag_groups(language: str | None = None) -> list[tuple[str, list[str]]]:
    """The tags offered, in the order they are shown."""
    return [(name, list(tags)) for name, tags in TAG_GROUPS]


def all_tags(language: str | None) -> set[str]:
    return {tag for _, tags in tag_groups(language) for tag in tags}


def language_name(language: str | None) -> str:
    code = (language or "").strip().lower()
    return next((item.name for item in SUPPORTED_LANGUAGES if item.code == code), "Language")


def is_generated(playlist_id: str | None) -> bool:
    return bool(playlist_id) and playlist_id.startswith(GENERATED_PREFIX)


@dataclass
class PoolSong:
    spotify_track_id: str
    name: str
    artists: list[str]
    album_images: list[dict] | None
    duration_ms: int | None
    # In how many playlists across Mimic the song sits.
    popularity: int
    # How many different meaningful words the lyrics have.
    words: int
    tags: set[str] = field(default_factory=set)
    # Already in one of the learner's own playlists. Such songs are never offered.
    owned: bool = False


def _playable(user: User, track_id=PlaylistTrack.spotify_track_id):
    """Which stored songs the account's music service can play."""
    if user.music_service == "youtube_music":
        return track_id.like("yt.%")
    plain = and_(not_(track_id.like("yt.%")), not_(track_id.like("am.%")))
    if user.music_service == "spotify":
        return plain
    # Apple Music plays its own songs, and Spotify ones Apple Music is not known to lack.
    missing_on_apple = select(TrackLink.spotify_track_id).where(TrackLink.apple_song_id.is_(None))
    return or_(track_id.like("am.%"), and_(plain, track_id.not_in(missing_on_apple)))


async def load_pool(session: AsyncSession, user: User, language: str) -> list[PoolSong]:
    """Every song Mimic could put in a playlist for this learner, most widely held first."""
    from app.services.youtube_music import _song_key

    popularity = func.count(func.distinct(PlaylistTrack.playlist_id))
    ranked = (
        select(PlaylistTrack.spotify_track_id, popularity.label("popularity"))
        .join(TrackLyrics, TrackLyrics.spotify_track_id == PlaylistTrack.spotify_track_id)
        .where(
            TrackLyrics.status == "found",
            TrackLyrics.lyrics_body.is_not(None),
            func.lower(TrackLyrics.lyrics_language) == language,
            _playable(user),
        )
        .group_by(PlaylistTrack.spotify_track_id)
        .order_by(popularity.desc(), PlaylistTrack.spotify_track_id)
        .limit(POOL_LIMIT * 2)
    )
    counts = {track_id: count for track_id, count in (await session.execute(ranked)).all()}
    rows = await session.execute(
        select(PlaylistTrack, TrackLyrics.lyrics_body, TrackLyrics.provider_track_id)
        .join(TrackLyrics, TrackLyrics.spotify_track_id == PlaylistTrack.spotify_track_id)
        .where(PlaylistTrack.spotify_track_id.in_(counts))
        .distinct(PlaylistTrack.spotify_track_id)
        .order_by(PlaylistTrack.spotify_track_id)
    )
    songs: dict[tuple[str, str], PoolSong] = {}
    # The same recording under two names ("Nozomi" and 望み) shares one set of lyrics.
    by_lyrics: dict[int, PoolSong] = {}

    def add(track, lyrics_body: str | None, lyrics_id: int | None, count: int) -> None:
        # The same song is often stored under several ids (a single and its album); keep one.
        key = _song_key(track.name, track.artists)
        known = songs.get(key) or (by_lyrics.get(lyrics_id) if lyrics_id is not None else None)
        if known is not None:
            known.popularity += count
            return
        song = PoolSong(
            spotify_track_id=track.spotify_track_id,
            name=track.name,
            artists=list(track.artists or []),
            album_images=track.album_images,
            duration_ms=track.duration_ms,
            popularity=count,
            words=len(song_words(lyrics_body or "", language)),
        )
        songs[key] = song
        if lyrics_id is not None:
            by_lyrics[lyrics_id] = song

    for track, lyrics_body, lyrics_id in rows.all():
        add(track, lyrics_body, lyrics_id, counts[track.spotify_track_id])

    # Songs found on the music service's charts that nobody has in a playlist yet. Being on
    # a chart, each counts as widely held.
    found = await session.execute(
        select(DiscoveredSong, TrackLyrics.lyrics_body, TrackLyrics.provider_track_id)
        .join(TrackLyrics, TrackLyrics.spotify_track_id == DiscoveredSong.spotify_track_id)
        .where(
            TrackLyrics.status == "found",
            TrackLyrics.lyrics_body.is_not(None),
            func.lower(TrackLyrics.lyrics_language) == language,
            _playable(user, DiscoveredSong.spotify_track_id),
        )
        .order_by(DiscoveredSong.discovered_at, DiscoveredSong.spotify_track_id)
        .limit(POOL_LIMIT)
    )
    for track, lyrics_body, lyrics_id in found.all():
        add(track, lyrics_body, lyrics_id, 2)

    own_rows = await session.execute(
        select(PlaylistTrack.spotify_track_id, PlaylistTrack.name, PlaylistTrack.artists)
        .join(Playlist, Playlist.id == PlaylistTrack.playlist_id)
        .where(Playlist.user_id == user.id)
    )
    own_ids: set[str] = set()
    own_keys: set[tuple[str, str]] = set()
    for track_id, name, artists in own_rows.all():
        own_ids.add(track_id)
        own_keys.add(_song_key(name, artists))
    for key, song in songs.items():
        song.owned = song.spotify_track_id in own_ids or key in own_keys

    # A made playlist is for finding new music: a song the learner already has in a playlist
    # is never put in one, not even to fill a short list.
    pool = sorted(
        (song for song in songs.values() if not song.owned),
        key=lambda song: (-song.popularity, song.spotify_track_id),
    )
    pool = [song for song in pool if song.words > 0][:POOL_LIMIT]
    if user.music_service == "apple_music":
        # A song from another country's charts is not always on Apple Music where the learner lives.
        from app.db.models import AppleMusicCredential
        from app.services.song_discovery import unplayable_on_apple_music

        storefront = await session.scalar(
            select(AppleMusicCredential.storefront).where(AppleMusicCredential.user_id == user.id)
        )
        if storefront:
            missing = await unplayable_on_apple_music(
                session, storefront, [song.spotify_track_id for song in pool if not song.owned]
            )
            pool = [song for song in pool if song.spotify_track_id not in missing]
    return pool


async def _tag_batch(songs: list[PoolSong], allowed: list[str], language: str) -> dict[str, list[str]]:
    try:
        return await asyncio.wait_for(
            generate_song_tags(
                songs=[
                    {"id": str(index), "title": song.name, "artist": ", ".join(song.artists[:2])}
                    for index, song in enumerate(songs)
                ],
                allowed_tags=allowed,
                language_name=language_name(language),
            ),
            timeout=TAG_TIMEOUT_SECONDS,
        )
    except (OpenAIError, asyncio.TimeoutError) as exc:
        logger.warning("Could not tag %d songs: %s", len(songs), exc)
        return {}


async def attach_tags(session: AsyncSession, pool: list[PoolSong], language: str) -> None:
    """Give every song of the pool its tags, asking the language model for songs not seen before."""
    if not pool:
        return
    by_id = {song.spotify_track_id: song for song in pool}
    rows = await session.execute(select(TrackTags).where(TrackTags.spotify_track_id.in_(by_id)))
    tagged: set[str] = set()
    for row in rows.scalars().all():
        by_id[row.spotify_track_id].tags = set(row.tags or [])
        tagged.add(row.spotify_track_id)

    # Asked for by the model: everything except what is measured here.
    allowed = sorted(all_tags(language) - {SHORT_SONGS})
    untagged = [song for song in pool if song.spotify_track_id not in tagged][: TAG_BATCH * TAG_BATCHES]
    batches = [untagged[start : start + TAG_BATCH] for start in range(0, len(untagged), TAG_BATCH)]
    answers = await asyncio.gather(*(_tag_batch(batch, allowed, language) for batch in batches))
    for batch, answer in zip(batches, answers):
        if not answer:
            continue
        for index, song in enumerate(batch):
            song.tags = {tag for tag in answer.get(str(index), []) if tag in allowed}
            await session.execute(
                insert(TrackTags)
                .values(spotify_track_id=song.spotify_track_id, tags=sorted(song.tags))
                .on_conflict_do_nothing(index_elements=["spotify_track_id"])
            )
    await session.commit()

    # Held by several accounts, or short: measured, not guessed.
    for song in pool:
        if song.popularity >= 2:
            song.tags.add(POPULAR)
        if song.duration_ms and song.duration_ms < SHORT_SONG_MS:
            song.tags.add(SHORT_SONGS)


def _matches(song: PoolSong, wanted: list[set[str]]) -> int:
    """In how many of the tag groups the learner picked from the song has one of the picked tags."""
    return sum(1 for group in wanted if song.tags & group)


def choose_songs(
    pool: list[PoolSong],
    *,
    tags: list[str],
    level: str,
    count: int,
    language: str | None = None,
    seed: int = 0,
) -> tuple[list[PoolSong], int]:
    """Pick the playlist: best tag fit first, then the right difficulty, with some chance.

    Returns the songs and how many of them fit at least one picked tag. Songs that fit no tag
    fill the list up when too few do, so a playlist always comes out.
    """
    if not pool:
        return [], 0
    picked = set(tags)
    wanted = [group for _, names in tag_groups(language) if (group := picked & set(names))]
    target = _LEVEL_TARGET.get(level, _LEVEL_TARGET["new"])
    by_words = sorted(pool, key=lambda song: (song.words, song.spotify_track_id))
    place = {song.spotify_track_id: index / max(len(by_words) - 1, 1) for index, song in enumerate(by_words)}
    chance = random.Random(seed)

    def score(song: PoolSong) -> float:
        level_fit = 1 - abs(place[song.spotify_track_id] - target)
        return _matches(song, wanted) * 3 + level_fit * 2 + chance.random()

    ranked = sorted((song for song in pool if not song.owned), key=lambda song: -score(song))
    chosen: list[PoolSong] = []
    per_artist: dict[str, int] = {}
    for song in ranked:
        artist = (song.artists[0] if song.artists else "").strip().lower()
        if artist and per_artist.get(artist, 0) >= MAX_PER_ARTIST:
            continue
        per_artist[artist] = per_artist.get(artist, 0) + 1
        chosen.append(song)
        if len(chosen) >= count:
            break
    matched = sum(1 for song in chosen if _matches(song, wanted)) if wanted else len(chosen)
    return chosen, matched


def clamp_count(count: int | None) -> int:
    return max(MIN_SONGS, min(MAX_SONGS, count or DEFAULT_SONGS))


async def new_word_count(
    session: AsyncSession, user: User, language: str, track_ids: list[str]
) -> int:
    """How many different words the songs hold that the learner has no card for yet."""
    from app.services.song_knowledge import learner_card_words

    if not track_ids:
        return 0
    rows = await session.execute(
        select(TrackLyrics.lyrics_body).where(TrackLyrics.spotify_track_id.in_(track_ids))
    )
    words: set[frozenset[str]] = set()
    for (lyrics_body,) in rows.all():
        words |= song_words(lyrics_body or "", language)
    card_words = await learner_card_words(session, user.id, language)
    return sum(1 for spellings in words if spellings.isdisjoint(card_words))


async def unused_name(session: AsyncSession, user_id: uuid.UUID, wanted: str) -> str:
    """The name, with a number after it when the learner already has a playlist called that."""
    names = set(
        (await session.execute(select(Playlist.name).where(Playlist.user_id == user_id))).scalars().all()
    )
    if wanted not in names:
        return wanted
    number = 2
    while f"{wanted} {number}" in names:
        number += 1
    return f"{wanted} {number}"


async def store_generated_playlist(
    session: AsyncSession,
    user: User,
    *,
    name: str,
    description: str | None,
    image_url: str | None,
    track_ids: list[str],
) -> Playlist | None:
    """Save the picked songs as a playlist of the learner's. None when no song could be used."""
    from datetime import UTC, datetime

    from app.services.playlists import _COPIED_TRACK_FIELDS

    rows = await session.execute(
        select(PlaylistTrack)
        .where(PlaylistTrack.spotify_track_id.in_(track_ids), _playable(user))
        .distinct(PlaylistTrack.spotify_track_id)
        .order_by(PlaylistTrack.spotify_track_id)
    )
    sources = {track.spotify_track_id: track for track in rows.scalars().all()}
    found = await session.execute(
        select(DiscoveredSong).where(
            DiscoveredSong.spotify_track_id.in_(track_ids),
            DiscoveredSong.spotify_track_id.not_in(list(sources) or [""]),
            _playable(user, DiscoveredSong.spotify_track_id),
        )
    )
    sources.update({song.spotify_track_id: song for song in found.scalars().all()})
    ordered = [sources[track_id] for track_id in dict.fromkeys(track_ids) if track_id in sources]
    if not ordered:
        return None
    playlist = Playlist(
        user_id=user.id,
        spotify_id=f"{GENERATED_PREFIX}{uuid.uuid4().hex[:24]}",
        name=(await unused_name(session, user.id, name))[:512],
        description=description,
        image_url=image_url,
        track_count=len(ordered),
        synced_at=datetime.now(UTC),
    )
    session.add(playlist)
    await session.flush()
    copied = [name for name in _COPIED_TRACK_FIELDS if name not in ("position", "added_at")]
    for position, source in enumerate(ordered):
        session.add(
            PlaylistTrack(
                playlist_id=playlist.id,
                position=position,
                added_at=playlist.synced_at,
                **{name: getattr(source, name) for name in copied},
            )
        )
    await session.commit()
    return playlist
