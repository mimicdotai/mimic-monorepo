"""Client for LRCLIB (https://lrclib.net), a free lyrics API that needs no key.

The lookup tries the exact track signature first and falls back to a filtered search, because
LRCLIB matches titles and artists exactly (after folding case and accents) and Spotify titles
often carry version suffixes such as " - Remastered 2011".
"""

import asyncio
import logging
import random
import re
import statistics
import time
import unicodedata
from dataclasses import dataclass

import httpx

from app.config import get_settings
from app.services.lyrics_language import detect_lyrics_language

logger = logging.getLogger(__name__)

PROVIDER_NAME = "lrclib"
# LRCLIB allows roughly 90 requests a minute per IP for clients that identify themselves.
MIN_REQUEST_INTERVAL_SECONDS = 0.7
MAX_RATE_LIMIT_RETRIES = 2
DEFAULT_RETRY_AFTER_SECONDS = 5.0
MAX_RETRY_AFTER_SECONDS = 30.0
TRANSIENT_RETRY_DELAY_SECONDS = 2.0
UNDETERMINED_LANGUAGE = "und"

_VERSION_KEYWORDS = (
    r"remaster\w*|remasteris\w*|live|radio edit|single version|album version|mono|stereo|acoustic|"
    r"ac[uú]stic[oa]|bonus track|deluxe|explicit|clean|edit|mix|version|versione|versjon|from\b.*|"
    r"instrumental|karaoke|demo"
)
_VERSION_KEYWORD = re.compile(rf"\b({_VERSION_KEYWORDS})\b", re.IGNORECASE)
_DASH_TAIL = re.compile(r"\s+[-–—]\s+(?=[^-–—]*$)(?P<tail>.*)$")
_BRACKET_GROUP = re.compile(r"\s*[\(\[]([^\)\]]*)[\)\]]")
_FEATURING = re.compile(r"^(feat\.?|ft\.?|featuring|with|con|avec|med)\s", re.IGNORECASE)
_LRC_TIMESTAMP = re.compile(r"^\[[0-9:.]+\]\s?", re.MULTILINE)

_request_lock = asyncio.Lock()
_last_request_started = 0.0


class LrclibError(Exception):
    """LRCLIB rejected the request in a way that will not change on retry."""

    def __init__(self, *, status_code: int, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(message)


class LrclibTransientError(Exception):
    """LRCLIB could not answer right now (timeout, rate limit, server error). Try again later."""

    def __init__(self, *, status_code: int | None, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class FetchedLyrics:
    """A definitive answer from the provider. Transient failures never become one of these."""

    status: str  # found | not_found | instrumental
    provider: str = PROVIDER_NAME
    provider_track_id: int | None = None
    lyrics_body: str | None = None
    synced_lyrics: str | None = None
    lyrics_language: str | None = None


def _fold(value: str | None) -> str:
    """Casefold, strip accents and punctuation, collapse spaces (for comparing names)."""
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = text.casefold().replace("ø", "o").replace("æ", "ae").replace("ß", "ss").replace("đ", "d").replace("ł", "l")
    text = re.sub(r"[^\w\s]", " ", text).replace("_", " ")
    return re.sub(r"\s+", " ", text).strip()


def clean_track_title(title: str) -> str:
    """Remove version decorations: "Song - Remastered 2011" and "Song (feat. X)" become "Song"."""
    cleaned = title.strip()
    while True:
        match = _DASH_TAIL.search(cleaned)
        if match and _VERSION_KEYWORD.search(match.group("tail")):
            cleaned = cleaned[: match.start()].strip()
            continue
        break

    def _drop_decoration(match: re.Match[str]) -> str:
        inner = match.group(1)
        return "" if _FEATURING.search(inner) or _VERSION_KEYWORD.search(inner) else match.group(0)

    cleaned = _BRACKET_GROUP.sub(_drop_decoration, cleaned).strip()
    return cleaned or title.strip()


def _lyrics_text(record: dict) -> str:
    """plainLyrics, or syncedLyrics with the LRC timestamps removed."""
    plain = record.get("plainLyrics")
    if plain:
        return str(plain)
    synced = record.get("syncedLyrics")
    if synced:
        return _LRC_TIMESTAMP.sub("", str(synced))
    return ""


def _normalize_body(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def _is_latin_only(text: str) -> bool:
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return False
    latin = sum(1 for char in letters if ord(char) < 0x250)
    return latin / len(letters) >= 0.9


def _is_suspect(text: str) -> bool:
    """Latin-script text with no detectable language is usually a romanised copy."""
    return _is_latin_only(text) and detect_lyrics_language(text) is None


def _artist_matches(spotify_artists: list[str], candidate_artist: str | None) -> bool:
    candidate = f" {_fold(candidate_artist)} "
    return any(f" {_fold(artist)} " in candidate for artist in spotify_artists if _fold(artist))


def _title_matches(title_raw: str, title_clean: str, candidate_title: str | None) -> bool:
    folded = _fold(candidate_title)
    if folded in (_fold(title_raw), _fold(title_clean)):
        return True
    return _fold(clean_track_title(candidate_title or "")) == _fold(title_clean)


def pick_best_candidate(
    candidates: list[dict],
    *,
    title_raw: str,
    title_clean: str,
    artists: list[str],
    duration_seconds: int | None,
) -> tuple[dict | None, bool]:
    """Choose the best search result. Returns (record, an instrumental version matched)."""
    kept: list[dict] = []
    instrumental = False
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        if not _title_matches(title_raw, title_clean, candidate.get("trackName")):
            continue
        if not _artist_matches(artists, candidate.get("artistName")):
            continue
        if candidate.get("instrumental"):
            instrumental = True
            continue
        if not _lyrics_text(candidate).strip():
            continue
        kept.append(candidate)

    if not kept:
        return None, instrumental

    median_length = statistics.median(len(_lyrics_text(candidate)) for candidate in kept)

    def sort_key(candidate: dict) -> tuple[int, int, int, int, int]:
        text = _lyrics_text(candidate)
        romanised = 1 if _is_latin_only(text) else 0
        # Records far from the usual length are bilingual or annotated copies.
        outlier = 0 if 0.85 <= len(text) / median_length <= 1.15 else 1
        if duration_seconds is None:
            duration_bucket = 0
        else:
            distance = abs(float(candidate.get("duration") or 0) - duration_seconds)
            duration_bucket = 0 if distance <= 2 else 1 if distance <= 5 else 2 if distance <= 10 else 3
        return (romanised, outlier, duration_bucket, 0 if candidate.get("plainLyrics") else 1, int(candidate.get("id") or 0))

    return sorted(kept, key=sort_key)[0], instrumental


LENGTH_MATCH_TOLERANCE_SECONDS = 2.0


def pick_by_length(
    candidates: list[dict],
    *,
    artists: list[str],
    duration_seconds: int,
) -> dict | None:
    """The artist's one song of this length, or None when that does not single out a song."""
    kept: list[dict] = []
    for candidate in candidates:
        if not isinstance(candidate, dict) or candidate.get("instrumental"):
            continue
        # The whole artist name must match, not just a word of it.
        if not any(_fold(artist) == _fold(candidate.get("artistName")) for artist in artists):
            continue
        if not _lyrics_text(candidate).strip():
            continue
        if abs(float(candidate.get("duration") or 0) - duration_seconds) > LENGTH_MATCH_TOLERANCE_SECONDS:
            continue
        kept.append(candidate)
    titles = {_fold(clean_track_title(candidate.get("trackName") or "")) for candidate in kept}
    if len(titles) != 1:
        return None  # nothing, or two different songs of the same length: do not guess
    # Prefer the song in its own script over a romanised copy.
    return sorted(kept, key=lambda c: (1 if _is_latin_only(_lyrics_text(c)) else 0, int(c.get("id") or 0)))[0]


def pick_by_title(
    candidates: list[dict],
    *,
    title_raw: str,
    title_clean: str,
    duration_seconds: int,
) -> dict | None:
    """A song of this title and length, whoever it is filed under.

    Music services write many artists' names in Latin letters (Michelle Pan) where the lyrics
    are filed under the name in its own script (潘越雲), so the artist cannot be compared. Only
    for titles not written in Latin letters, which are seldom shared by unrelated songs of the
    same length.
    """
    if len(_fold(title_clean)) < 2 or _is_latin_only(title_clean):
        return None
    kept: list[dict] = []
    for candidate in candidates:
        if not isinstance(candidate, dict) or candidate.get("instrumental"):
            continue
        if not _title_matches(title_raw, title_clean, candidate.get("trackName")):
            continue
        if not _lyrics_text(candidate).strip():
            continue
        if abs(float(candidate.get("duration") or 0) - duration_seconds) > LENGTH_MATCH_TOLERANCE_SECONDS:
            continue
        kept.append(candidate)
    if not kept:
        return None
    return sorted(
        kept,
        key=lambda c: (
            1 if _is_latin_only(_lyrics_text(c)) else 0,
            0 if c.get("syncedLyrics") else 1,
            int(c.get("id") or 0),
        ),
    )[0]


def _retry_after_seconds(response: httpx.Response) -> float:
    try:
        seconds = float(response.headers.get("Retry-After", ""))
    except ValueError:
        seconds = DEFAULT_RETRY_AFTER_SECONDS
    seconds = min(max(seconds, 1.0), MAX_RETRY_AFTER_SECONDS)
    return seconds * (1 + random.uniform(0, 0.3))


async def _wait_for_turn() -> None:
    """Space requests out process-wide: the LRCLIB limit is per IP, shared by every user's sync."""
    global _last_request_started
    async with _request_lock:
        wait = _last_request_started + MIN_REQUEST_INTERVAL_SECONDS - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        _last_request_started = time.monotonic()


async def _lrclib_get(client: httpx.AsyncClient, path: str, params: dict) -> dict | list | None:
    """GET a LRCLIB endpoint. Returns parsed JSON, or None for "no such track"."""
    rate_limit_retries = 0
    transient_retried = False
    while True:
        await _wait_for_turn()
        try:
            response = await client.get(path, params=params)
        except httpx.HTTPError as exc:
            if not transient_retried:
                transient_retried = True
                await asyncio.sleep(TRANSIENT_RETRY_DELAY_SECONDS)
                continue
            raise LrclibTransientError(status_code=None, message=f"LRCLIB request failed: {exc!r}") from exc

        status_code = response.status_code
        if status_code == 404:
            return None
        if status_code in {429, 503}:
            if rate_limit_retries < MAX_RATE_LIMIT_RETRIES:
                rate_limit_retries += 1
                delay = _retry_after_seconds(response)
                logger.warning("LRCLIB answered %s on %s, retrying in %.1fs", status_code, path, delay)
                await asyncio.sleep(delay)
                continue
            raise LrclibTransientError(status_code=status_code, message="LRCLIB is rate limiting or overloaded")
        if status_code == 408 or status_code >= 500:
            if not transient_retried:
                transient_retried = True
                await asyncio.sleep(TRANSIENT_RETRY_DELAY_SECONDS)
                continue
            raise LrclibTransientError(status_code=status_code, message=f"LRCLIB server error {status_code}")
        if response.is_error:
            raise LrclibError(status_code=status_code, message=response.text[:300])

        try:
            return response.json()
        except ValueError as exc:
            raise LrclibTransientError(status_code=status_code, message="LRCLIB returned a non-JSON body") from exc


def create_lrclib_client() -> httpx.AsyncClient:
    settings = get_settings()
    return httpx.AsyncClient(
        base_url=settings.lrclib_api_url.rstrip("/"),
        headers={"User-Agent": settings.lrclib_user_agent},
        timeout=httpx.Timeout(10.0, connect=5.0),
    )


def _to_fetched(record: dict) -> FetchedLyrics:
    record_id = record.get("id")
    provider_track_id = record_id if isinstance(record_id, int) else None
    if record.get("instrumental"):
        return FetchedLyrics(status="instrumental", provider_track_id=provider_track_id)

    body = _normalize_body(_lyrics_text(record))
    if not body:
        return FetchedLyrics(status="not_found", provider_track_id=provider_track_id)

    synced = record.get("syncedLyrics")
    return FetchedLyrics(
        status="found",
        provider_track_id=provider_track_id,
        lyrics_body=body,
        synced_lyrics=str(synced) if synced else None,
        lyrics_language=detect_lyrics_language(body) or UNDETERMINED_LANGUAGE,
    )


async def fetch_track_lyrics(
    client: httpx.AsyncClient,
    *,
    track_name: str,
    artists: list[str],
    duration_ms: int | None = None,
    match_by_length: bool = False,
) -> FetchedLyrics:
    """Look one track up on LRCLIB.

    ``match_by_length`` adds a last attempt for a song whose title cannot be trusted (YouTube
    gives some Japanese songs a romanised title): the artist's song of exactly this length.

    Raises LrclibTransientError when LRCLIB cannot answer right now and LrclibError when it
    rejects the request outright.
    """
    title_raw = track_name.strip()
    artist_names = [artist for artist in artists if artist and artist.strip()]
    if not title_raw or not artist_names:
        return FetchedLyrics(status="not_found")

    title_clean = clean_track_title(title_raw)
    primary_artist = artist_names[0].strip()
    duration_seconds = round(duration_ms / 1000) if duration_ms else None
    if duration_seconds is not None and not 1 <= duration_seconds <= 3600:
        duration_seconds = None

    async def get_exact(title: str, *, with_duration: bool) -> dict | None:
        params: dict = {"track_name": title, "artist_name": primary_artist}
        if with_duration:
            params["duration"] = duration_seconds
        payload = await _lrclib_get(client, "/api/get", params)
        return payload if isinstance(payload, dict) else None

    async def search() -> tuple[dict | None, bool]:
        payload = await _lrclib_get(
            client,
            "/api/search",
            {"track_name": title_clean, "artist_name": primary_artist},
        )
        return pick_best_candidate(
            payload if isinstance(payload, list) else [],
            title_raw=title_raw,
            title_clean=title_clean,
            artists=artist_names,
            duration_seconds=duration_seconds,
        )

    record: dict | None = None
    if duration_seconds is not None:
        record = await get_exact(title_raw, with_duration=True)
    if record is None:
        record = await get_exact(title_raw, with_duration=False)
    if record is None and title_clean != title_raw:
        record = await get_exact(title_clean, with_duration=False)

    if record is None:
        best, instrumental = await search()
        if best is None and match_by_length and duration_seconds is not None:
            payload = await _lrclib_get(client, "/api/search", {"q": primary_artist})
            best = pick_by_length(
                payload if isinstance(payload, list) else [],
                artists=artist_names,
                duration_seconds=duration_seconds,
            )
        if best is None and duration_seconds is not None and not _is_latin_only(title_clean):
            payload = await _lrclib_get(client, "/api/search", {"track_name": title_clean})
            best = pick_by_title(
                payload if isinstance(payload, list) else [],
                title_raw=title_raw,
                title_clean=title_clean,
                duration_seconds=duration_seconds,
            )
        if best is None:
            return FetchedLyrics(status="instrumental" if instrumental else "not_found")
        return _to_fetched(best)

    if record.get("instrumental"):
        return _to_fetched(record)

    if _is_suspect(_lyrics_text(record)):
        # Probably a romanised copy: see whether the same song exists in its own script.
        best, _ = await search()
        if best is not None and best.get("id") != record.get("id") and not _is_suspect(_lyrics_text(best)):
            record = best

    return _to_fetched(record)
