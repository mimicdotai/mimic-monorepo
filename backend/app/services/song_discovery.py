"""Finding songs nobody has brought into Mimic yet, to build playlists from.

Each music service is asked for what is popular in the country of the language being
studied: Apple Music's charts, Spotify's search by style, YouTube's most played music videos.
What comes back is kept in discovered_songs; lyrics are then looked up, and only songs whose
lyrics are in the language end up in a playlist.
"""

import asyncio
import logging
import time
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.apple import developer_token
from app.db.models import (
    AppleSongAvailability,
    DiscoveredSong,
    DiscoveryRun,
    FollowedArtist,
    GoogleCredential,
    PlaylistTrack,
    TrackLyrics,
    User,
)
from app.db.session import async_session_factory
from app.services import apple_music, youtube_music
from app.services.lrclib_api import (
    FetchedLyrics,
    LrclibError,
    LrclibTransientError,
    create_lrclib_client,
    fetch_track_lyrics,
)

logger = logging.getLogger(__name__)

# The charts change slowly; reading them again sooner would mostly find the same songs.
RUN_EVERY = timedelta(days=5)
# A run that found nothing (service down, not allowed) is tried again sooner.
EMPTY_RUN_EVERY = timedelta(minutes=2)
# So is one that left too few songs with lyrics in the language to build a playlist from.
THIN_RUN_EVERY = timedelta(minutes=15)
FEW_USABLE = 20
LYRICS_AT_ONCE = 5
TITLE_LOOKUP_SINCE = datetime(2026, 12, 19, 23, 50, tzinfo=UTC)
BACKGROUND_SECONDS = 300.0

# Where most music in each language is listened to: the country whose charts are read.
REGIONS: dict[str, tuple[str, ...]] = {
    "ja": ("jp",), "ko": ("kr",), "zh": ("tw",), "es": ("es", "mx"), "fr": ("fr",), "de": ("de",),
    "it": ("it",), "pt": ("br", "pt"), "tr": ("tr",), "nl": ("nl",), "pl": ("pl",), "sv": ("se",),
    "no": ("no",), "da": ("dk",), "fi": ("fi",), "ru": ("ru",), "uk": ("ua",), "vi": ("vn",),
    "id": ("id",), "ne": ("np",),
}  # fmt: skip

# Apple Music's own numbers for styles, read in addition to the overall chart.
APPLE_GENRES = (14, 21, 18, 20, 15, 10, 17, 7)  # pop, rock, hip-hop, alternative, R&B, songwriter, dance, electronic
APPLE_LANGUAGE_GENRES = {"ja": (27,), "ko": (51,)}  # J-Pop, K-Pop
APPLE_PAGE = 50
# Apple Music's own playlists: how many are read from the charts and per search, and in all.
APPLE_CHART_PLAYLISTS = 20
APPLE_SEARCH_PLAYLISTS = 5
APPLE_PLAYLISTS_MAX = 25
APPLE_PLAYLIST_SONGS = 100

# The names Spotify files artists of each language under.
SPOTIFY_GENRES: dict[str, tuple[str, ...]] = {
    "ja": ("j-pop", "j-rock", "japanese indie", "city pop"),
    "ko": ("k-pop", "k-indie", "korean r&b", "k-rap"),
    "zh": ("mandopop", "c-pop", "taiwan pop", "taiwan indie", "chinese indie", "chinese r&b", "chinese hip hop"),
    "es": ("spanish pop", "latin pop", "rock en espanol", "reggaeton"),
    "fr": ("french pop", "chanson", "french hip hop", "variete francaise"),
    "de": ("german pop", "german hip hop", "german rock", "schlager"),
    "it": ("italian pop", "italian hip hop", "italian indie pop"),
    "pt": ("mpb", "sertanejo", "brazilian pop", "portuguese pop"),
    "tr": ("turkish pop", "turkish rock", "turkish hip hop"),
    "nl": ("dutch pop", "dutch hip hop", "nederpop"),
    "pl": ("polish pop", "polish hip hop", "polish rock"),
    "sv": ("swedish pop", "swedish hip hop", "svensk indie"),
    "no": ("norwegian pop", "norwegian hip hop", "norwegian rock"),
    "da": ("danish pop", "danish hip hop", "danish rock"),
    "fi": ("finnish pop", "suomi rock", "finnish hip hop"),
    "ru": ("russian pop", "russian rock", "russian hip hop"),
    "uk": ("ukrainian pop", "ukrainian rock", "ukrainian hip hop"),
    "vi": ("v-pop", "vietnamese hip hop", "vietnamese indie"),
    "id": ("indonesian pop", "indonesian indie", "indonesian hip hop"),
    "ne": ("nepali pop", "nepali indie", "nepali rock"),
}
# Spotify's styles are filed loosely, and a style search can come back with little that is sung
# in the language. Well-known singers of the language are searched for by name as well...
SPOTIFY_ARTISTS: dict[str, tuple[str, ...]] = {
    "zh": (
        "Jay Chou", "JJ Lin", "G.E.M.", "Mayday", "Eason Chan", "Hebe Tien", "Jolin Tsai", "A-Lin",
        "Eric Chou", "WeiBird", "Crowd Lu", "Accusefive", "Sodagreen", "Stefanie Sun", "Khalil Fong",
        "Lala Hsu", "Yoga Lin", "Karencici", "9m88", "No Party For Cao Dong", "deca joins", "Faye Wong",
        "Teresa Teng", "S.H.E", "Fish Leong", "Jam Hsiao", "Bii", "Shi Shi", "Wanting", "Tanya Chua",
    ),
}  # fmt: skip
# ...and so are everyday words written the way only that language writes them, which turn up in
# song titles.
SPOTIFY_WORDS: dict[str, tuple[str, ...]] = {
    "zh": ("我們", "愛你", "不是", "沒有", "想你", "什麼"),
    "ja": ("あなた", "きみ", "ない", "ように"),
    "ko": ("사랑", "우리", "너를", "없는"),
}
SPOTIFY_WORD_PAGES = 2
# Searched for on Apple Music when its charts give nothing: how each language names its own music.
APPLE_SEARCH_TERMS: dict[str, tuple[str, ...]] = {
    "ja": ("J-Pop", "邦楽"), "ko": ("K-Pop", "가요"), "zh": ("華語流行", "Mandopop"),
    "es": ("pop español", "éxitos en español"), "fr": ("chanson française", "variété française"),
    "de": ("deutsch pop", "deutschrap"), "it": ("musica italiana", "pop italiano"),
    "pt": ("MPB", "música brasileira"), "tr": ("Türkçe pop", "Türkçe rock"),
    "nl": ("Nederlandstalig", "Nederpop", "Hollandse hits"), "pl": ("polski pop", "polskie hity"),
    "sv": ("svensk pop", "svenska hits"), "no": ("norsk pop", "norske hits"),
    "da": ("dansk pop", "danske hits"), "fi": ("suomipop", "suomihitit"),
    "ru": ("русский поп", "русские хиты"), "uk": ("українська музика", "українські хіти"),
    "vi": ("V-Pop", "nhạc trẻ"), "id": ("pop Indonesia", "lagu Indonesia"),
    "ne": ("Nepali pop", "नेपाली गीत"),
}  # fmt: skip
APPLE_SEARCH_PAGE = 25
APPLE_SEARCH_PAGES = 3
# Fewer chart songs than this and the search above is used as well.
APPLE_TOO_FEW = 40
SPOTIFY_PAGE = 10
SPOTIFY_PAGES = 5
SPOTIFY_API = "https://api.spotify.com/v1"
YOUTUBE_MAX = 200


# --- Reading what is popular ---


async def _apple_playlist_songs(
    client: httpx.AsyncClient, headers: dict, language: str, notes: list[str]
) -> list[dict]:
    """The songs in Apple Music's own popular playlists for the country, and in playlists found
    by what the language calls its music."""
    songs: list[dict] = []
    for region in REGIONS.get(language, ()):
        playlist_ids: list[str] = []
        response = await client.get(
            f"{apple_music.APPLE_MUSIC_API}/v1/catalog/{region}/charts",
            params={"types": "playlists", "limit": APPLE_CHART_PLAYLISTS},
            headers=headers,
        )
        if response.is_error:
            notes.append(f"playlists {response.status_code}")
            if response.status_code in {401, 403, 429}:
                return songs
        else:
            for chart in (response.json().get("results") or {}).get("playlists") or []:
                playlist_ids += [item["id"] for item in chart.get("data") or [] if item.get("id")]
        for term in APPLE_SEARCH_TERMS.get(language, ()):
            response = await client.get(
                f"{apple_music.APPLE_MUSIC_API}/v1/catalog/{region}/search",
                params={"term": term, "types": "playlists", "limit": APPLE_SEARCH_PLAYLISTS},
                headers=headers,
            )
            if response.is_error:
                notes.append(f"playlist search {response.status_code}")
                continue
            found = ((response.json().get("results") or {}).get("playlists") or {}).get("data") or []
            playlist_ids += [item["id"] for item in found if item.get("id")]
        for playlist_id in list(dict.fromkeys(playlist_ids))[:APPLE_PLAYLISTS_MAX]:
            response = await client.get(
                f"{apple_music.APPLE_MUSIC_API}/v1/catalog/{region}/playlists/{playlist_id}/tracks",
                params={"limit": APPLE_PLAYLIST_SONGS},
                headers=headers,
            )
            if response.is_error:
                logger.warning("Apple Music playlist %s %s: %s", region, playlist_id, response.status_code)
                notes.append(f"playlist {response.status_code}")
                continue
            for item in response.json().get("data") or []:
                song = apple_music.map_song(item, storefront=region)
                if song:
                    songs.append(song)
    return songs


async def _apple_songs(language: str, notes: list[str]) -> list[dict]:
    headers = {"Authorization": f"Bearer {developer_token()}"}
    songs: list[dict] = []
    async with httpx.AsyncClient(timeout=20.0) as client:
        for region in REGIONS.get(language, ()):
            requests: list[dict] = [{"offset": 0}, {"offset": APPLE_PAGE}]
            requests += [{"genre": genre} for genre in APPLE_LANGUAGE_GENRES.get(language, ()) + APPLE_GENRES]
            url = f"{apple_music.APPLE_MUSIC_API}/v1/catalog/{region}/charts"
            for extra in requests:
                response = await client.get(
                    url, params={"types": "songs", "limit": APPLE_PAGE, **extra}, headers=headers
                )
                if response.status_code == 400:
                    # Asked in a way Apple does not take: once more in the plainest form.
                    plain = {key: value for key, value in extra.items() if key == "genre"}
                    response = await client.get(url, params={"types": "songs", **plain}, headers=headers)
                if response.is_error:
                    logger.warning(
                        "Apple Music chart %s %s: %s %s", region, extra, response.status_code, response.text[:200]
                    )
                    notes.append(f"charts {response.status_code}")
                    if response.status_code in {401, 403, 429}:
                        break  # the rest would be refused the same way
                    continue
                for chart in (response.json().get("results") or {}).get("songs") or []:
                    for item in chart.get("data") or []:
                        song = apple_music.map_song(item, storefront=region)
                        if song:
                            songs.append(song)

        songs.extend(await _apple_playlist_songs(client, headers, language, notes))

        if len({song["spotify_track_id"] for song in songs}) < APPLE_TOO_FEW:
            region = (REGIONS.get(language) or ("us",))[0]
            for term in APPLE_SEARCH_TERMS.get(language, ()):
                for page in range(APPLE_SEARCH_PAGES):
                    response = await client.get(
                        f"{apple_music.APPLE_MUSIC_API}/v1/catalog/{region}/search",
                        params={
                            "term": term,
                            "types": "songs",
                            "limit": APPLE_SEARCH_PAGE,
                            "offset": page * APPLE_SEARCH_PAGE,
                        },
                        headers=headers,
                    )
                    if response.is_error:
                        logger.warning("Apple Music search %s: %s %s", term, response.status_code, response.text[:200])
                        notes.append(f"search {response.status_code}")
                        break
                    items = ((response.json().get("results") or {}).get("songs") or {}).get("data") or []
                    songs.extend(song for item in items if (song := apple_music.map_song(item, storefront=region)))
                    if len(items) < APPLE_SEARCH_PAGE:
                        break
    return songs


def map_spotify_track(track: dict) -> dict | None:
    if not isinstance(track, dict) or not track.get("id") or not track.get("name") or track.get("is_local"):
        return None
    album = track.get("album") or {}
    return {
        "spotify_track_id": track["id"],
        "name": track["name"][:512],
        "artists": [artist["name"] for artist in track.get("artists") or [] if artist.get("name")],
        "album_name": album.get("name"),
        "album_images": album.get("images") or None,
        "duration_ms": track.get("duration_ms"),
        "spotify_uri": track.get("uri"),
    }


async def _spotify_songs(session: AsyncSession, user: User, language: str, notes: list[str]) -> list[dict]:
    from app.services.spotify_tokens import get_valid_spotify_access_token

    access_token = await get_valid_spotify_access_token(session, user.id)
    market = (REGIONS.get(language) or ("us",))[0].upper()
    songs: list[dict] = []
    searches = [(f'genre:"{genre}"', SPOTIFY_PAGES) for genre in SPOTIFY_GENRES.get(language, ())]
    searches += [(f'artist:"{artist}"', 1) for artist in SPOTIFY_ARTISTS.get(language, ())]
    searches += [(word, SPOTIFY_WORD_PAGES) for word in SPOTIFY_WORDS.get(language, ())]
    async with httpx.AsyncClient(timeout=20.0) as client:
        for query, pages in searches:
            for page in range(pages):
                response = await client.get(
                    f"{SPOTIFY_API}/search",
                    params={
                        "q": query,
                        "type": "track",
                        "market": market,
                        "limit": SPOTIFY_PAGE,
                        "offset": page * SPOTIFY_PAGE,
                    },
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                if response.is_error:
                    logger.warning("Spotify search %s: %s %s", query, response.status_code, response.text[:120])
                    notes.append(f"search {response.status_code}")
                    if response.status_code in {401, 403, 429}:
                        return songs  # the rest would be refused the same way
                    break
                items = ((response.json().get("tracks") or {}).get("items")) or []
                songs.extend(song for item in items if (song := map_spotify_track(item)))
                if len(items) < SPOTIFY_PAGE:
                    break
    return songs


async def _youtube_songs(session: AsyncSession, user: User, language: str, notes: list[str]) -> list[dict]:
    access_token = await youtube_music.get_valid_google_access_token(session, user.id)
    songs: list[dict] = []
    async with httpx.AsyncClient(timeout=20.0) as client:
        for region in REGIONS.get(language, ()):
            try:
                videos = await youtube_music._get_all(
                    client,
                    access_token,
                    "videos",
                    {
                        "part": "snippet,contentDetails,localizations",
                        "chart": "mostPopular",
                        "videoCategoryId": youtube_music.MUSIC_CATEGORY_ID,
                        "regionCode": region.upper(),
                    },
                    limit=YOUTUBE_MAX,
                )
            except youtube_music.YouTubeError as exc:
                logger.warning("YouTube chart %s: %s %s", region, exc.status_code, exc.message[:120])
                notes.append(f"charts {exc.status_code}")
                continue
            for video in videos:
                snippet = video.get("snippet") or {}
                item = {
                    "snippet": {**snippet, "videoOwnerChannelTitle": snippet.get("channelTitle")},
                    "contentDetails": {"videoId": video.get("id")},
                }
                song = youtube_music.map_video(item, video)
                if song:
                    songs.append(song)
    return songs


# --- More songs by artists already known to sing in the language ---

# How many artists are looked up each time the search runs, and how many songs of each are kept.
ARTISTS_AT_ONCE = 15
SONGS_PER_ARTIST = 20


def same_artist(wanted: str, artists: list[str]) -> bool:
    return any(artist.strip().casefold() == wanted.strip().casefold() for artist in artists)


async def artists_to_follow(session: AsyncSession, service: str, language: str, limit: int) -> list[str]:
    """Artists of songs with lyrics in the language whose other songs were not looked for yet.

    Songs the service cannot play are left out: a name from another service may be written
    differently there.
    """
    from app.services.lyrics import _primary_artist

    if service == "youtube_music":
        return []  # a search there costs a hundredth of the day's allowance
    done = set(
        (
            await session.execute(
                select(FollowedArtist.artist).where(
                    FollowedArtist.service == service, FollowedArtist.language == language
                )
            )
        ).scalars()
    )
    wanted: dict[str, int] = {}
    for model in (DiscoveredSong, PlaylistTrack):
        mine = model.spotify_track_id.like("am.%")
        if service == "spotify":
            mine = ~model.spotify_track_id.like("am.%") & ~model.spotify_track_id.like("yt.%")
        rows = await session.execute(
            select(model.artists)
            .join(TrackLyrics, TrackLyrics.spotify_track_id == model.spotify_track_id)
            .where(TrackLyrics.status == "found", func.lower(TrackLyrics.lyrics_language) == language, mine)
        )
        for (artists,) in rows.all():
            artist = (_primary_artist(list(artists or [])) or "").strip()
            if artist and artist != "Unknown Artist" and len(artist) <= 256 and artist not in done:
                wanted[artist] = wanted.get(artist, 0) + 1
    # Artists with the most songs known to be in the language first: the surest ones.
    return sorted(wanted, key=lambda artist: (-wanted[artist], artist))[:limit]


async def _spotify_artist_songs(client: httpx.AsyncClient, access_token: str, artist: str, market: str) -> list[dict]:
    songs: list[dict] = []
    for page in range(SONGS_PER_ARTIST // SPOTIFY_PAGE):
        response = await client.get(
            f"{SPOTIFY_API}/search",
            params={
                "q": f'artist:"{artist}"',
                "type": "track",
                "market": market,
                "limit": SPOTIFY_PAGE,
                "offset": page * SPOTIFY_PAGE,
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )
        response.raise_for_status()
        items = ((response.json().get("tracks") or {}).get("items")) or []
        songs.extend(song for item in items if (song := map_spotify_track(item)))
        if len(items) < SPOTIFY_PAGE:
            break
    return songs


async def _apple_artist_songs(client: httpx.AsyncClient, artist: str, region: str) -> list[dict]:
    response = await client.get(
        f"{apple_music.APPLE_MUSIC_API}/v1/catalog/{region}/search",
        params={"term": artist, "types": "songs", "limit": APPLE_SEARCH_PAGE},
        headers={"Authorization": f"Bearer {developer_token()}"},
    )
    response.raise_for_status()
    items = ((response.json().get("results") or {}).get("songs") or {}).get("data") or []
    return [song for item in items if (song := apple_music.map_song(item, storefront=region))]


# On YouTube a search is dear, but reading what a channel has put up costs next to nothing.
# So the channel of a song known to be in the language is read instead: the artist's own, or
# a label's, whose other songs are mostly in the language too.
YOUTUBE_CHANNEL_SONGS = 100


async def youtube_songs_to_follow(session: AsyncSession, language: str, limit: int) -> list[tuple[str, str]]:
    """Artists with a YouTube song in the language whose channel was not read yet, each with
    the id of one of their videos. The ones with the most such songs first."""
    from app.services.lyrics import _primary_artist

    done = set(
        (
            await session.execute(
                select(FollowedArtist.artist).where(
                    FollowedArtist.service == "youtube_music", FollowedArtist.language == language
                )
            )
        ).scalars()
    )
    count: dict[str, int] = {}
    video: dict[str, str] = {}
    for model in (DiscoveredSong, PlaylistTrack):
        rows = await session.execute(
            select(model.artists, model.spotify_track_id)
            .join(TrackLyrics, TrackLyrics.spotify_track_id == model.spotify_track_id)
            .where(
                TrackLyrics.status == "found",
                func.lower(TrackLyrics.lyrics_language) == language,
                model.spotify_track_id.like("yt.%"),
            )
        )
        for artists, track_id in rows.all():
            artist = (_primary_artist(list(artists or [])) or "").strip()
            if artist and artist != "Unknown Artist" and len(artist) <= 256 and artist not in done:
                count[artist] = count.get(artist, 0) + 1
                video.setdefault(artist, track_id[len(youtube_music.ID_PREFIX) :])
    order = sorted(count, key=lambda artist: (-count[artist], artist))[:limit]
    return [(artist, video[artist]) for artist in order]


def _song_length(song: dict) -> bool:
    length = song.get("duration_ms")
    return length is not None and youtube_music.SONG_MIN_MS <= length <= youtube_music.SONG_MAX_MS


async def follow_youtube_channels(session: AsyncSession, user: User, language: str) -> int:
    """Read the channels of songs already known to be in the language. Returns how many new
    songs that brought."""
    wanted = await youtube_songs_to_follow(session, language, ARTISTS_AT_ONCE)
    if not wanted:
        return 0
    access_token = await youtube_music.get_valid_google_access_token(session, user.id)
    added = 0
    read: set[str] = set()
    async with httpx.AsyncClient(timeout=20.0) as client:
        try:
            details = await youtube_music._video_details(client, access_token, [video for _, video in wanted])
        except (youtube_music.YouTubeError, httpx.HTTPError) as exc:
            logger.warning("Could not look up YouTube channels for %s: %s", language, exc)
            return 0
        for artist, video_id in wanted:
            channel = ((details.get(video_id) or {}).get("snippet") or {}).get("channelId")
            uploads = youtube_music.uploads_playlist_id(channel)
            songs: list[dict] = []
            if uploads and uploads not in read:
                read.add(uploads)
                try:
                    songs = await youtube_music._playlist_songs(
                        client, access_token, uploads, limit=YOUTUBE_CHANNEL_SONGS
                    )
                except youtube_music.YouTubeError as exc:
                    if exc.status_code != 404:
                        logger.warning("Could not read the YouTube channel of %s: %s", artist, exc.message[:120])
                        break  # refused (the day's allowance is used up): tried again next time
                except httpx.HTTPError as exc:
                    logger.warning("Could not read the YouTube channel of %s: %s", artist, exc)
                    break
            # Clips and trailers are left out by their length; lyrics decide about the rest.
            unique = {song["spotify_track_id"]: song for song in songs if _song_length(song)}
            for song in unique.values():
                result = await session.execute(
                    insert(DiscoveredSong)
                    .values(service="youtube_music", language=language, **song)
                    .on_conflict_do_nothing(index_elements=["spotify_track_id"])
                )
                added += result.rowcount or 0
            await session.execute(
                insert(FollowedArtist)
                .values(service="youtube_music", language=language, artist=artist, found=len(unique))
                .on_conflict_do_nothing()
            )
            await session.commit()
    logger.info("Read the YouTube channels of %d artists for %s: %d new songs", len(wanted), language, added)
    return added


async def follow_artists(session: AsyncSession, user: User, language: str) -> int:
    """Look for more songs by artists already known to sing in the language. Returns how many."""
    service = user.music_service
    if service == "youtube_music":
        return await follow_youtube_channels(session, user, language)
    artists = await artists_to_follow(session, service, language, ARTISTS_AT_ONCE)
    if not artists:
        return 0
    region = (REGIONS.get(language) or ("us",))[0]
    access_token = None
    if service == "spotify":
        from app.services.spotify_tokens import get_valid_spotify_access_token

        access_token = await get_valid_spotify_access_token(session, user.id)
    added = 0
    async with httpx.AsyncClient(timeout=20.0) as client:
        for artist in artists:
            try:
                if service == "spotify":
                    songs = await _spotify_artist_songs(client, access_token, artist, region.upper())
                else:
                    songs = await _apple_artist_songs(client, artist, region)
            except (httpx.HTTPError, ValueError, RuntimeError) as exc:
                logger.warning("Could not look up songs by %s on %s: %s", artist, service, exc)
                break  # refused or unreachable: the artist is tried again next time
            # A search also brings songs that only mention the name; keep the artist's own.
            unique = {
                song["spotify_track_id"]: song for song in songs if same_artist(artist, song["artists"])
            }
            for song in unique.values():
                result = await session.execute(
                    insert(DiscoveredSong)
                    .values(service=service, language=language, **song)
                    .on_conflict_do_nothing(index_elements=["spotify_track_id"])
                )
                added += result.rowcount or 0
            await session.execute(
                insert(FollowedArtist)
                .values(service=service, language=language, artist=artist, found=len(unique))
                .on_conflict_do_nothing()
            )
            await session.commit()
    logger.info("Followed %d %s artists for %s: %d new songs", len(artists), service, language, added)
    return added


# --- What a country's Apple Music can play ---

APPLE_IDS_AT_ONCE = 100


async def unplayable_on_apple_music(session: AsyncSession, storefront: str, track_ids: list[str]) -> set[str]:
    """Which of these Apple Music songs cannot be played in the country (storefront).

    A song from another country's charts may not be on Apple Music where the learner lives.
    Answers are kept; when Apple cannot be asked, a song counts as playable.
    """
    song_ids = {
        track_id.removeprefix(apple_music.ID_PREFIX): track_id
        for track_id in track_ids
        if track_id.startswith(apple_music.ID_PREFIX) and track_id.removeprefix(apple_music.ID_PREFIX).isdigit()
    }
    if not song_ids:
        return set()
    rows = await session.execute(
        select(AppleSongAvailability.song_id, AppleSongAvailability.available).where(
            AppleSongAvailability.storefront == storefront, AppleSongAvailability.song_id.in_(song_ids)
        )
    )
    known = {song_id: available for song_id, available in rows.all()}
    unknown = [song_id for song_id in song_ids if song_id not in known]
    if unknown:
        try:
            headers = {"Authorization": f"Bearer {developer_token()}"}
            async with httpx.AsyncClient(timeout=20.0) as client:
                for start in range(0, len(unknown), APPLE_IDS_AT_ONCE):
                    chunk = unknown[start : start + APPLE_IDS_AT_ONCE]
                    response = await client.get(
                        f"{apple_music.APPLE_MUSIC_API}/v1/catalog/{storefront}/songs",
                        params={"ids": ",".join(chunk)},
                        headers=headers,
                    )
                    if response.status_code == 404:
                        playable: set[str] = set()  # none of them is in this country's catalogue
                    elif response.is_error:
                        logger.warning("Apple Music availability %s: %s", storefront, response.status_code)
                        break
                    else:
                        # A song that is listed but cannot be streamed has no playParams.
                        playable = {
                            str(item.get("id"))
                            for item in response.json().get("data") or []
                            if (item.get("attributes") or {}).get("playParams")
                        }
                    for song_id in chunk:
                        known[song_id] = song_id in playable
                        await session.execute(
                            insert(AppleSongAvailability)
                            .values(storefront=storefront, song_id=song_id, available=song_id in playable)
                            .on_conflict_do_nothing(index_elements=["storefront", "song_id"])
                        )
            await session.commit()
        except (httpx.HTTPError, RuntimeError) as exc:
            logger.warning("Could not ask Apple Music what %s can play: %s", storefront, exc)
    return {song_ids[song_id] for song_id, available in known.items() if not available}


# --- Keeping it ---


async def read_charts(session: AsyncSession, user: User, language: str, *, force: bool = False) -> int:
    """Read what is popular on the account's music service, unless that was done lately."""
    service = user.music_service
    now = datetime.now(UTC)
    run = await session.get(DiscoveryRun, (service, language))
    if run is not None and not force:
        if not run.found:
            wait = EMPTY_RUN_EVERY
        elif await usable_count(session, service, language) < FEW_USABLE:
            wait = THIN_RUN_EVERY
        else:
            wait = RUN_EVERY
        if now - run.ran_at < wait:
            return 0
    notes: list[str] = []
    try:
        if service == "apple_music":
            songs = await _apple_songs(language, notes)
        elif service == "spotify":
            songs = await _spotify_songs(session, user, language, notes)
        else:
            songs = await _youtube_songs(session, user, language, notes)
    except (httpx.HTTPError, ValueError, RuntimeError) as exc:
        logger.warning("Could not read %s charts for %s: %s", service, language, exc)
        notes.append(f"{type(exc).__name__}: {exc}")
        songs = []
    note = ", ".join(dict.fromkeys(notes))[:200] or None
    unique = {song["spotify_track_id"]: song for song in songs}
    for song in unique.values():
        await session.execute(
            insert(DiscoveredSong)
            .values(service=service, language=language, **song)
            .on_conflict_do_nothing(index_elements=["spotify_track_id"])
        )
    await session.execute(
        insert(DiscoveryRun)
        .values(service=service, language=language, ran_at=now, found=len(unique), note=note)
        .on_conflict_do_update(
            index_elements=["service", "language"],
            set_={"ran_at": now, "found": len(unique), "note": note},
        )
    )
    await session.commit()
    logger.info("Read %s charts for %s: %d songs (%s)", service, language, len(unique), note or "no errors")
    return len(unique)


async def songs_waiting_for_lyrics(session: AsyncSession, service: str, language: str) -> list[DiscoveredSong]:
    # Songs that had no lyrics before lyrics were also looked for by title alone get one more try.
    looked_up = select(TrackLyrics.spotify_track_id).where(
        or_(
            TrackLyrics.status != "not_found",
            TrackLyrics.synced_at.is_(None),
            TrackLyrics.synced_at >= TITLE_LOOKUP_SINCE,
        )
    )
    rows = await session.execute(
        select(DiscoveredSong)
        .where(
            DiscoveredSong.service == service,
            DiscoveredSong.language == language,
            DiscoveredSong.spotify_track_id.not_in(looked_up),
        )
        .order_by(DiscoveredSong.discovered_at, DiscoveredSong.spotify_track_id)
    )
    return list(rows.scalars().all())


async def _look_up(client: httpx.AsyncClient, song: DiscoveredSong) -> FetchedLyrics | None:
    try:
        return await fetch_track_lyrics(
            client,
            track_name=song.name,
            artists=list(song.artists or []),
            duration_ms=song.duration_ms,
            match_by_length=song.spotify_track_id.startswith(("yt.", "am.")),
        )
    except LrclibTransientError:
        return None  # nothing is stored, so the song is tried again next time
    except LrclibError:
        return FetchedLyrics(status="error")


async def find_lyrics(
    session: AsyncSession, service: str, language: str, *, max_seconds: float, enough: int | None = None
) -> int:
    """Look up lyrics for discovered songs that have none yet. Returns how many were found.

    Stops early once ``enough`` songs with lyrics in the language have turned up.
    """
    from app.services.lyrics import _apply_fetched_lyrics, _primary_artist

    waiting = await songs_waiting_for_lyrics(session, service, language)
    started = time.monotonic()
    found = 0
    usable = 0
    async with create_lrclib_client() as client:
        for start in range(0, len(waiting), LYRICS_AT_ONCE):
            if time.monotonic() - started > max_seconds or (enough is not None and usable >= enough):
                break
            batch = waiting[start : start + LYRICS_AT_ONCE]
            answers = await asyncio.gather(*(_look_up(client, song) for song in batch))
            if all(answer is None for answer in answers):
                logger.warning("Stopping lyric lookup for discovered songs: LRCLIB is not answering")
                break
            synced_at = datetime.now(UTC)
            for song, fetched in zip(batch, answers):
                if fetched is None:
                    continue
                status = await _apply_fetched_lyrics(
                    session,
                    spotify_track_id=song.spotify_track_id,
                    track_name=song.name,
                    artist_name=_primary_artist(list(song.artists or [])),
                    fetched=fetched,
                    synced_at=synced_at,
                )
                found += status == "found"
                usable += status == "found" and (fetched.lyrics_language or "").lower() == language
            await session.commit()
    return found


async def usable_count(session: AsyncSession, service: str, language: str) -> int:
    """Discovered songs whose lyrics were found and are in the language."""
    return (
        await session.scalar(
            select(func.count())
            .select_from(DiscoveredSong)
            .join(TrackLyrics, TrackLyrics.spotify_track_id == DiscoveredSong.spotify_track_id)
            .where(
                DiscoveredSong.service == service,
                DiscoveredSong.language == language,
                TrackLyrics.status == "found",
                func.lower(TrackLyrics.lyrics_language) == language,
            )
        )
        or 0
    )


async def why_empty(session: AsyncSession, service: str, language: str) -> str:
    """A short account of the search so far, shown when no playlist could be made."""
    run = await session.get(DiscoveryRun, (service, language))
    if run is None:
        return "The charts have not been read yet."
    known = await session.scalar(
        select(func.count()).select_from(DiscoveredSong).where(
            DiscoveredSong.service == service, DiscoveredSong.language == language
        )
    )
    if not known:
        return f"The charts could not be read ({run.note or 'nothing came back'})."
    waiting = len(await songs_waiting_for_lyrics(session, service, language))
    rows = await session.execute(
        select(TrackLyrics.status, func.lower(TrackLyrics.lyrics_language), func.count())
        .join(DiscoveredSong, DiscoveredSong.spotify_track_id == TrackLyrics.spotify_track_id)
        .where(DiscoveredSong.service == service, DiscoveredSong.language == language)
        .group_by(TrackLyrics.status, func.lower(TrackLyrics.lyrics_language))
    )
    in_language = other_language = no_lyrics = 0
    for status, lyrics_language, count in rows.all():
        if status != "found":
            no_lyrics += count
        elif lyrics_language == language:
            in_language += count
        else:
            other_language += count
    parts = [f"{known} songs found on the charts"]
    if waiting:
        parts.append(f"{waiting} not checked for lyrics yet")
    if no_lyrics:
        parts.append(f"{no_lyrics} have no lyrics")
    if other_language:
        parts.append(f"{other_language} are sung in another language")
    if in_language:
        parts.append(f"{in_language} are already in your playlists")
    return ", ".join(parts) + "."


# One search at a time per service and language, however many people open the screen.
_in_progress: set[tuple[str, str]] = set()


def is_searching(service: str, language: str) -> bool:
    return (service, language) in _in_progress


async def discover(
    session: AsyncSession,
    user: User,
    language: str,
    *,
    max_seconds: float,
    enough: int | None = None,
    follow: bool = False,
) -> None:
    """Read the charts if it is time to, then look up lyrics for what is still waiting.

    With ``follow``, more songs by the artists that turned out to sing in the language are
    looked for afterwards, and their lyrics looked up too.
    """
    key = (user.music_service, language)
    if key in _in_progress:
        return
    _in_progress.add(key)
    try:
        await read_charts(session, user, language)
        started = time.monotonic()
        await find_lyrics(session, key[0], language, max_seconds=max_seconds, enough=enough)
        if follow and await follow_artists(session, user, language):
            left = max_seconds - (time.monotonic() - started)
            await find_lyrics(session, key[0], language, max_seconds=max(left, 60.0))
    finally:
        _in_progress.discard(key)


# --- Every language, once after start-up ---

# A language with fewer usable songs than this on a service is looked for again at start-up.
SWEEP_BELOW = 60
SWEEP_SECONDS = 120.0
SWEEP_STARTS_AFTER = 60.0
SWEEP_ACCOUNTS = 3


async def _sweep_accounts(session: AsyncSession, service: str) -> list[User]:
    """The accounts last signed in on a service, whose access the search borrows."""
    query = select(User)
    if service == "spotify":
        query = query.where(User.spotify_id.is_not(None))
    elif service == "youtube_music":
        query = query.join(GoogleCredential, GoogleCredential.user_id == User.id).where(
            User.spotify_id.is_(None), User.google_id.is_not(None)
        )
    else:
        query = query.where(User.spotify_id.is_(None), User.google_id.is_(None))
    rows = await session.execute(query.order_by(User.last_login_at.desc().nulls_last()).limit(SWEEP_ACCOUNTS))
    return list(rows.scalars().all())


async def sweep_languages() -> None:
    """Look for songs in every language that has few, on every service somebody uses. Run
    in the background after start-up, so a language is not empty for its first learner."""
    await asyncio.sleep(SWEEP_STARTS_AFTER)
    for service in ("youtube_music", "apple_music", "spotify"):
        try:
            async with async_session_factory() as session:
                accounts = [user.id for user in await _sweep_accounts(session, service)]
        except Exception:
            logger.exception("Sweep: could not list %s accounts", service)
            continue
        for language in sorted(REGIONS):
            for user_id in accounts:
                try:
                    async with async_session_factory() as session:
                        if await usable_count(session, service, language) >= SWEEP_BELOW:
                            break
                        user = await session.get(User, user_id)
                        if user is None:
                            continue
                        await discover(session, user, language, max_seconds=SWEEP_SECONDS, follow=True)
                        logger.info(
                            "Sweep: %s %s now has %d usable songs",
                            service, language, await usable_count(session, service, language),
                        )  # fmt: skip
                    break
                except Exception:
                    # This account's access has run out, or the service refused: the next one.
                    logger.exception("Sweep: %s %s failed with one account", service, language)


async def discover_task(user_id, language: str) -> None:
    """The same in the background, started when the learner opens the playlist maker."""
    try:
        async with async_session_factory() as session:
            user = await session.get(User, user_id)
            if user is not None:
                await discover(session, user, language, max_seconds=BACKGROUND_SECONDS, follow=True)
    except Exception:
        logger.exception("Song discovery failed for %s", language)
