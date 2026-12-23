"""Reading a person's YouTube Music playlists and storing them like Spotify ones.

YouTube Music has no interface of its own; its playlists are ordinary YouTube playlists and
its songs are YouTube videos. They go into the same tables as Spotify's with ids prefixed
"yt." so lyrics, translations and flashcards work the same way.
"""

import logging
import re
import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.encryption import decrypt_token, encrypt_token
from app.auth.google import refresh_google_tokens
from app.db.models import GoogleCredential, Playlist, PlaylistTrack

logger = logging.getLogger(__name__)

YOUTUBE_API = "https://www.googleapis.com/youtube/v3"
ID_PREFIX = "yt."
LIKED_PLAYLIST_ID = f"{ID_PREFIX}liked"
MUSIC_CATEGORY_ID = "10"
# Bands often upload their own songs under a general category instead of "Music". Videos in
# these are kept when they are about as long as a song; what has no lyrics is never shown.
# 1 Film & Animation, 22 People & Blogs, 23 Comedy, 24 Entertainment.
SONG_LIKE_CATEGORY_IDS = frozenset({"1", "22", "23", "24"})
SONG_MIN_MS = 60 * 1000
SONG_MAX_MS = 10 * 60 * 1000
PAGE_SIZE = 50
MAX_PLAYLISTS = 50
MAX_PLAYLIST_ITEMS = 300
# Liked music first ("LM"); plain liked videos ("LL") when YouTube will not list that one.
LIKED_SOURCE_IDS = ("LM", "LL")


class YouTubeError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def is_youtube_id(value: str | None) -> bool:
    return bool(value) and value.startswith(ID_PREFIX)


# Words that mark a bracket as decoration rather than part of the song's name.
_DECORATION = (
    r"official|video|audio|lyrics?|\bm/?v\b|visuali[sz]er|\bhd\b|\b4k\b|\bhq\b|color coded|"
    r"remaster(?:ed)?|full version|performance|teaser|trailer|subtitles?|"
    r"officiel|oficial|ufficiale|offiziell\w*|videoclip|v[ií]deo|"
    r"가사|歌詞|公式|ミュージックビデオ|ライブ"
)
_BRACKETED = re.compile(
    r"\s*[\(\[\{【〔［（][^\)\]\}】〕］）]*(?:" + _DECORATION + r")[^\)\]\}】〕］）]*[\)\]\}】〕］）]",
    re.IGNORECASE,
)
# The same words left bare at the end of a title: "... Official MV", "... [Lyrics] 4K".
_TRAILING = re.compile(
    r"(?:\s*[\|｜/／-])?\s+(?:official\s+)?(?:music\s+)?"
    r"(?:video|audio|lyric\s+video|lyrics|m/?v|4k|hd|hq)\s*$",
    re.IGNORECASE,
)
_SEPARATOR = re.compile(r"\s+[-–—/／]\s+|\s*[｜|]\s*")
_QUOTED = re.compile(
    r"^(?P<artist>.+?)\s*(?:[「『“\"](?P<title>[^」』”\"]+)[」』”\"]|\s['‘](?P<single>[^'’]+)['’](?=\s|$))"
)
_CHANNEL_NOISE = re.compile(r"\s*(?:-\s*topic|vevo|official(?:\s+channel)?|channel|公式(?:チャンネル)?)\s*$", re.IGNORECASE)


def _clean_channel(channel: str) -> str:
    cleaned = channel.strip()
    for _ in range(2):  # "ArtistVEVO", "Artist Official Channel"
        cleaned = _CHANNEL_NOISE.sub("", cleaned).strip()
    return cleaned or channel.strip()


def _same_name(left: str, right: str) -> bool:
    return bool(right) and re.sub(r"\s+", "", left).casefold() == re.sub(r"\s+", "", right).casefold()


def parse_video_title(title: str, channel: str | None) -> tuple[str, list[str]]:
    """Work out the song's name and artist from a YouTube video's title and channel."""
    channel = (channel or "").strip()
    title = title.strip()
    if channel.endswith(" - Topic"):
        # YouTube's own album uploads: the title is the song, the channel is the artist.
        return title, [channel.removesuffix(" - Topic").strip()]

    cleaned = _BRACKETED.sub("", title).strip()
    for _ in range(3):  # "... Official Video HD"
        cleaned = _TRAILING.sub("", cleaned).strip()
    cleaned = cleaned or title
    quoted = _QUOTED.match(cleaned)
    if quoted:
        song = quoted.group("title") or quoted.group("single")
        return song.strip(), [quoted.group("artist").strip(" -–—/")]

    artist = _clean_channel(channel)
    parts = [part.strip() for part in _SEPARATOR.split(cleaned) if part.strip()]
    if len(parts) >= 2:
        # When one part is the channel's name, that part is the artist wherever it stands
        # ("Song / Artist"). Otherwise "Artist - Song" is by far the most common order.
        named = [index for index, part in enumerate(parts) if _same_name(part, artist)]
        artist_index = named[0] if named else 0
        song = next(part for index, part in enumerate(parts) if index != artist_index)
        return song.strip("\"'“”"), [parts[artist_index]]
    # "Artist Song" with nothing between them: take the artist's name off either end.
    if artist and len(cleaned) > len(artist) + 1:
        folded, name = cleaned.casefold(), artist.casefold()
        if folded.startswith(name + " "):
            return cleaned[len(artist) :].strip(" \"'“”"), [artist]
        if folded.endswith(" " + name):
            return cleaned[: -len(artist)].strip(" \"'“”"), [artist]
    return cleaned.strip("\"'“”"), [artist] if artist else []


_DURATION = re.compile(r"^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$")


def parse_duration_ms(value: str | None) -> int | None:
    """An ISO 8601 length such as "PT3M45S" in milliseconds."""
    match = _DURATION.match(value or "")
    if not match or not any(match.groups()):
        return None
    days, hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return (((days * 24 + hours) * 60 + minutes) * 60 + seconds) * 1000


def thumbnail_images(thumbnails: dict | None) -> list[dict] | None:
    """YouTube thumbnails as a largest-first list, the shape Spotify artwork is stored in."""
    images = [
        {"url": image["url"], "height": image.get("height"), "width": image.get("width")}
        for image in (thumbnails or {}).values()
        if isinstance(image, dict) and image.get("url")
    ]
    images.sort(key=lambda image: image.get("width") or 0, reverse=True)
    return images or None


def original_title(title: str, details: dict) -> str:
    """The video's title in the language it is sung in, when YouTube has one.

    YouTube shows some songs under a translated or romanised title ("Nozomi" for 望み) and
    keeps the original as a "localization". Lyrics are filed under the original.
    """
    localizations = details.get("localizations")
    sung_in = ((details.get("snippet") or {}).get("defaultAudioLanguage") or "").split("-")[0].lower()
    if not isinstance(localizations, dict) or not sung_in:
        return title
    for language, localized in localizations.items():
        if language.split("-")[0].lower() == sung_in and isinstance(localized, dict):
            return (localized.get("title") or "").strip() or title
    return title


def map_video(item: dict, details: dict | None) -> dict | None:
    """One playlist item as the fields of a stored track, or None if it is not a playable song."""
    snippet = item.get("snippet") or {}
    video_id = (item.get("contentDetails") or {}).get("videoId") or (snippet.get("resourceId") or {}).get("videoId")
    channel = snippet.get("videoOwnerChannelTitle")
    if not video_id or not channel or details is None:
        return None  # deleted or private videos have no owner and no details
    category = (details.get("snippet") or {}).get("categoryId")
    duration_ms = parse_duration_ms((details.get("contentDetails") or {}).get("duration"))
    if category != MUSIC_CATEGORY_ID:
        song_length = duration_ms is not None and SONG_MIN_MS <= duration_ms <= SONG_MAX_MS
        if category not in SONG_LIKE_CATEGORY_IDS or not song_length:
            return None
    name, artists = parse_video_title(original_title(snippet.get("title") or "", details), channel)
    if not name:
        return None
    return {
        "spotify_track_id": f"{ID_PREFIX}{video_id}",
        "name": name[:512],
        "artists": artists,
        "album_name": None,
        "album_images": thumbnail_images(snippet.get("thumbnails")),
        "duration_ms": duration_ms,
        "spotify_uri": f"https://music.youtube.com/watch?v={video_id}",
    }


async def save_google_tokens(session: AsyncSession, user_id: uuid.UUID, token_data: dict) -> None:
    credential = await session.scalar(select(GoogleCredential).where(GoogleCredential.user_id == user_id))
    expires_at = datetime.now(UTC) + timedelta(seconds=int(token_data.get("expires_in") or 3600))
    if credential is None:
        credential = GoogleCredential(user_id=user_id, access_token="", expires_at=expires_at)
        session.add(credential)
    credential.access_token = encrypt_token(token_data["access_token"])
    credential.expires_at = expires_at
    if token_data.get("refresh_token"):
        credential.refresh_token = encrypt_token(token_data["refresh_token"])
    if token_data.get("scope"):
        credential.scopes = token_data["scope"]
    await session.commit()


async def exported_playlist_ids(session: AsyncSession, user_id: uuid.UUID) -> set[str]:
    """Ids, on the music service, of the copies of playlists this person made in Mimic."""
    rows = await session.execute(
        select(Playlist.exported_id).where(Playlist.user_id == user_id, Playlist.exported_id.is_not(None))
    )
    return set(rows.scalars().all())


async def has_youtube_music(session: AsyncSession, user_id: uuid.UUID) -> bool:
    found = await session.scalar(select(GoogleCredential.id).where(GoogleCredential.user_id == user_id))
    return found is not None


async def get_valid_google_access_token(session: AsyncSession, user_id: uuid.UUID) -> str:
    credential = await session.scalar(select(GoogleCredential).where(GoogleCredential.user_id == user_id))
    if credential is None:
        raise ValueError("YouTube Music is not connected")
    if credential.expires_at > datetime.now(UTC) + timedelta(seconds=60):
        return decrypt_token(credential.access_token)
    if not credential.refresh_token:
        raise ValueError("YouTube Music access has expired. Sign in again to reconnect.")
    try:
        token_data = await refresh_google_tokens(decrypt_token(credential.refresh_token))
    except httpx.HTTPStatusError as exc:
        # The person removed Mimic's access in their Google account.
        await session.delete(credential)
        await session.commit()
        raise ValueError("YouTube Music access has expired. Sign in again to reconnect.") from exc
    await save_google_tokens(session, user_id, token_data)
    return token_data["access_token"]


async def _get(client: httpx.AsyncClient, access_token: str, path: str, params: dict) -> dict:
    response = await client.get(
        f"{YOUTUBE_API}/{path}",
        params=params,
        headers={"Authorization": f"Bearer {access_token}"},
    )
    if response.is_error:
        raise YouTubeError(response.status_code, response.text[:300])
    return response.json()


async def _get_all(
    client: httpx.AsyncClient, access_token: str, path: str, params: dict, *, limit: int
) -> list[dict]:
    items: list[dict] = []
    page_token: str | None = None
    while True:
        page = await _get(
            client,
            access_token,
            path,
            {**params, "maxResults": PAGE_SIZE, **({"pageToken": page_token} if page_token else {})},
        )
        items.extend(page.get("items") or [])
        page_token = page.get("nextPageToken")
        if not page_token or len(items) >= limit:
            return items[:limit]


async def _video_details(client: httpx.AsyncClient, access_token: str, video_ids: list[str]) -> dict[str, dict]:
    """Category and length for each video, asked for fifty at a time."""
    details: dict[str, dict] = {}
    unique = list(dict.fromkeys(video_ids))
    for start in range(0, len(unique), PAGE_SIZE):
        page = await _get(
            client,
            access_token,
            "videos",
            {
                "part": "snippet,contentDetails,localizations",
                "id": ",".join(unique[start : start + PAGE_SIZE]),
            },
        )
        for video in page.get("items") or []:
            details[video["id"]] = video
    return details


def uploads_playlist_id(channel_id: str | None) -> str | None:
    """The playlist YouTube keeps of everything a channel has put up."""
    if not channel_id or not channel_id.startswith("UC") or len(channel_id) < 4:
        return None
    return "UU" + channel_id[2:]


async def _playlist_songs(
    client: httpx.AsyncClient, access_token: str, playlist_id: str, *, limit: int = MAX_PLAYLIST_ITEMS
) -> list[dict]:
    items = await _get_all(
        client,
        access_token,
        "playlistItems",
        {"part": "snippet,contentDetails", "playlistId": playlist_id},
        limit=limit,
    )
    video_ids = [
        video_id for item in items if (video_id := (item.get("contentDetails") or {}).get("videoId"))
    ]
    details = await _video_details(client, access_token, video_ids) if video_ids else {}
    songs: list[dict] = []
    seen: set[str] = set()
    for item in items:
        video_id = (item.get("contentDetails") or {}).get("videoId")
        song = map_video(item, details.get(video_id))
        if song and song["spotify_track_id"] not in seen:
            seen.add(song["spotify_track_id"])
            songs.append(song)
    return songs


async def _store_playlist(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    playlist_id: str,
    name: str,
    description: str | None,
    link: str | None,
    songs: list[dict],
    synced_at: datetime,
) -> Playlist:
    playlist = await session.scalar(
        select(Playlist).where(Playlist.user_id == user_id, Playlist.spotify_id == playlist_id)
    )
    if playlist is None:
        playlist = Playlist(user_id=user_id, spotify_id=playlist_id, name=name)
        session.add(playlist)
    first_images = songs[0]["album_images"] or []
    playlist.name = name[:512]
    playlist.description = description or None
    playlist.spotify_uri = link
    playlist.image_url = first_images[0]["url"] if first_images else None
    playlist.synced_at = synced_at
    playlist.track_count = len(songs)
    await session.flush()
    await session.execute(delete(PlaylistTrack).where(PlaylistTrack.playlist_id == playlist.id))
    for position, song in enumerate(songs):
        session.add(PlaylistTrack(playlist_id=playlist.id, position=position, **song))
    return playlist


async def sync_youtube_music_playlists(session: AsyncSession, user_id: uuid.UUID) -> dict:
    """Bring the person's YouTube Music playlists and liked songs into Mimic."""
    access_token = await get_valid_google_access_token(session, user_id)
    synced_at = datetime.now(UTC)
    synced_playlists = 0
    synced_tracks = 0
    seen_ids: set[str] = set()

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            playlists = await _get_all(
                client,
                access_token,
                "playlists",
                {"part": "snippet,contentDetails", "mine": "true"},
                limit=MAX_PLAYLISTS,
            )
        except YouTubeError as exc:
            if exc.status_code == 404:
                playlists = []  # a Google account that has never used YouTube has no channel
            elif exc.status_code in {401, 403} and "quota" not in exc.message.lower():
                raise ValueError(
                    "YouTube did not allow reading your playlists. Sign in again and keep the YouTube box ticked."
                ) from exc
            else:
                raise

        # A copy of a playlist made in Mimic is already shown as that playlist.
        exported = await exported_playlist_ids(session, user_id)
        for data in playlists:
            youtube_id = data.get("id")
            snippet = data.get("snippet") or {}
            if not youtube_id or youtube_id in exported:
                continue
            try:
                songs = await _playlist_songs(client, access_token, youtube_id)
            except YouTubeError as exc:
                logger.warning("Skipped YouTube playlist %s: %s", youtube_id, exc.message[:120])
                continue
            if not songs:
                continue  # a playlist with no music in it has nothing to learn from
            playlist = await _store_playlist(
                session,
                user_id,
                playlist_id=f"{ID_PREFIX}{youtube_id}"[:64],
                name=snippet.get("title") or "Untitled playlist",
                description=snippet.get("description"),
                link=f"https://music.youtube.com/playlist?list={youtube_id}",
                songs=songs,
                synced_at=synced_at,
            )
            seen_ids.add(playlist.spotify_id)
            synced_tracks += len(songs)
            synced_playlists += 1

        for source_id in LIKED_SOURCE_IDS:
            try:
                liked = await _playlist_songs(client, access_token, source_id)
            except YouTubeError as exc:
                logger.info("YouTube liked list %s unavailable: %s", source_id, exc.message[:120])
                continue
            if liked:
                playlist = await _store_playlist(
                    session,
                    user_id,
                    playlist_id=LIKED_PLAYLIST_ID,
                    name="Liked music",
                    description="Songs you liked on YouTube Music",
                    link="https://music.youtube.com/playlist?list=LM",
                    songs=liked,
                    synced_at=synced_at,
                )
                seen_ids.add(playlist.spotify_id)
                synced_tracks += len(liked)
                synced_playlists += 1
                break

    # Only the person's own YouTube playlists are cleaned up here. A starter playlist added in
    # Mimic is not in their YouTube library, so it would otherwise look like a removed one.
    from app.services.starter_playlists import starter_youtube_playlist_ids

    starters = {f"{ID_PREFIX}{youtube_id}" for youtube_id in starter_youtube_playlist_ids()}
    existing = await session.execute(select(Playlist.spotify_id).where(Playlist.user_id == user_id))
    removed = {
        playlist_id
        for playlist_id in existing.scalars().all()
        if is_youtube_id(playlist_id) and playlist_id not in seen_ids and playlist_id not in starters
    }
    if removed:
        await session.execute(
            delete(Playlist).where(Playlist.user_id == user_id, Playlist.spotify_id.in_(removed))
        )
    await session.commit()
    await replace_spotify_starters(session, user_id)
    logger.info(
        "YouTube Music sync complete for user %s: %d playlists, %d tracks, %d removed",
        user_id,
        synced_playlists,
        synced_tracks,
        len(removed),
    )
    return {
        "playlists_synced": synced_playlists,
        "tracks_synced": synced_tracks,
        "playlists_removed": len(removed),
        "playlists_skipped": 0,
        "skipped_playlists": [],
        "synced_at": synced_at.isoformat(),
    }


async def fetch_public_playlist(session: AsyncSession, user_id: uuid.UUID, youtube_id: str) -> dict | None:
    """A playlist anyone can see (a Mimic starter playlist), read with the person's own sign-in.

    Returns {"name", "description", "songs"} or None when YouTube does not have it.
    """
    access_token = await get_valid_google_access_token(session, user_id)
    fetched: dict | None = None
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            page = await _get(client, access_token, "playlists", {"part": "snippet", "id": youtube_id})
            items = page.get("items") or []
            if items:
                snippet = items[0].get("snippet") or {}
                fetched = {
                    "name": snippet.get("title") or "Starter playlist",
                    "description": snippet.get("description") or None,
                    "songs": await _playlist_songs(client, access_token, youtube_id),
                }
    except (YouTubeError, httpx.HTTPError) as exc:
        logger.warning("YouTube would not list playlist %s: %s", youtube_id, exc)
    if fetched and fetched["songs"]:
        return fetched
    # YouTube only lists a private playlist for its owner. If the owner uses Mimic, their
    # synced copy holds the same songs.
    return await _stored_playlist_copy(session, youtube_id) or fetched


_SONG_FIELDS = (
    "spotify_track_id",
    "name",
    "artists",
    "album_name",
    "album_images",
    "duration_ms",
    "spotify_uri",
)


async def _stored_playlist_copy(session: AsyncSession, youtube_id: str) -> dict | None:
    """The most complete copy of a YouTube playlist that any account has synced."""
    source = await session.scalar(
        select(Playlist)
        .where(Playlist.spotify_id == f"{ID_PREFIX}{youtube_id}", Playlist.track_count > 0)
        .order_by(Playlist.track_count.desc(), Playlist.synced_at.desc())
        .limit(1)
    )
    if source is None:
        return None
    rows = await session.execute(
        select(PlaylistTrack).where(PlaylistTrack.playlist_id == source.id).order_by(PlaylistTrack.position)
    )
    songs = [{field: getattr(track, field) for field in _SONG_FIELDS} for track in rows.scalars().all()]
    if not songs:
        return None
    return {"name": source.name, "description": source.description, "songs": songs}


async def add_public_playlist(session: AsyncSession, user_id: uuid.UUID, youtube_id: str) -> int:
    """Bring a public playlist's songs into the person's Mimic library. Returns how many."""
    playlist = await fetch_public_playlist(session, user_id, youtube_id)
    if playlist is None or not playlist["songs"]:
        raise ValueError("The starter playlist is not available right now")
    await _store_playlist(
        session,
        user_id,
        playlist_id=f"{ID_PREFIX}{youtube_id}"[:64],
        name=playlist["name"],
        description=playlist["description"],
        link=f"https://music.youtube.com/playlist?list={youtube_id}",
        songs=playlist["songs"],
        synced_at=datetime.now(UTC),
    )
    await session.commit()
    return len(playlist["songs"])


def _song_key(name: str, artists: list[str] | None) -> tuple[str, str]:
    from app.services.lrclib_api import _fold, clean_track_title

    return _fold(clean_track_title(name or "")), _fold((artists or [""])[0])


async def replace_spotify_starters(session: AsyncSession, user_id: uuid.UUID) -> int:
    """Swap a YouTube account's copies of Spotify starter playlists for the YouTube ones.

    Accounts made before YouTube starter playlists existed were given a copy of the Spotify
    playlist, whose songs a YouTube account cannot play. The YouTube playlist takes its place
    and the person's cards move over to the same songs on YouTube. Returns how many playlists
    were replaced.
    """
    from app.config import get_settings
    from app.db.models import Flashcard
    from app.services.starter_playlists import starter_playlist_id, starter_youtube_playlist_id

    replaced = 0
    for language in get_settings().starter_youtube_playlists:
        spotify_id = starter_playlist_id(language)
        youtube_id = starter_youtube_playlist_id(language)
        if not spotify_id or not youtube_id:
            continue
        old = await session.scalar(
            select(Playlist).where(Playlist.user_id == user_id, Playlist.spotify_id == spotify_id)
        )
        if old is None:
            continue
        try:
            await add_public_playlist(session, user_id, youtube_id)
        except (ValueError, YouTubeError, httpx.HTTPError) as exc:
            logger.info("Keeping Spotify starter %s for user %s: %s", spotify_id, user_id, exc)
            continue

        new_tracks = await session.execute(
            select(PlaylistTrack.spotify_track_id, PlaylistTrack.name, PlaylistTrack.artists)
            .join(Playlist, Playlist.id == PlaylistTrack.playlist_id)
            .where(Playlist.user_id == user_id, Playlist.spotify_id == f"{ID_PREFIX}{youtube_id}")
        )
        on_youtube = {_song_key(name, artists): track_id for track_id, name, artists in new_tracks.all()}
        old_tracks = await session.execute(
            select(PlaylistTrack.spotify_track_id, PlaylistTrack.name, PlaylistTrack.artists).where(
                PlaylistTrack.playlist_id == old.id
            )
        )
        for old_id, name, artists in old_tracks.all():
            new_id = on_youtube.get(_song_key(name, artists))
            if new_id:
                # Cards made from the unplayable copy now point at the song that can be played.
                await session.execute(
                    update(Flashcard)
                    .where(Flashcard.user_id == user_id, Flashcard.spotify_track_id == old_id)
                    .values(spotify_track_id=new_id)
                )
        await session.delete(old)
        await session.commit()
        replaced += 1
    if replaced:
        logger.info("Replaced %d Spotify starter playlists with YouTube ones for user %s", replaced, user_id)
    return replaced
