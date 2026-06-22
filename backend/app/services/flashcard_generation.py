import asyncio
import hashlib
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.data.supported_languages import validate_language_code
from app.db.models import Playlist, PlaylistTrack, TrackLyrics
from app.services.openai_client import OpenAIError, generate_flashcard_content, synthesize_speech
from app.services.r2_storage import upload_audio

logger = logging.getLogger(__name__)

SELECTION_TYPES = frozenset({"word", "verse"})
DRAFT_CACHE_TTL = timedelta(hours=1)


class FlashcardRateLimitError(Exception):
    pass


class FlashcardConfigError(Exception):
    pass


@dataclass
class TrackContext:
    spotify_track_id: str
    track_name: str
    artist_name: str
    lyrics_body: str
    lyrics_language: str | None


@dataclass
class FlashcardDraft:
    front_word: str
    reading: str | None
    meaning: str
    example_lyric: str
    example_translation: str
    notes: str | None
    source: dict
    audio: dict


_draft_cache: dict[str, tuple[datetime, FlashcardDraft]] = {}
_rate_limit_buckets: dict[uuid.UUID, list[datetime]] = {}


def ensure_flashcard_services_configured() -> None:
    settings = get_settings()
    missing = [
        name
        for name, value in {
            "OPENAI_COMPATIBLE_KEY": settings.openai_compatible_key,
            "S3_URL": settings.s3_url,
            "S3_ACCESS_ID": settings.s3_access_id,
            "S3_SECRET_ACCESS_KEY": settings.s3_secret_access_key,
        }.items()
        if not value
    ]
    if missing:
        raise FlashcardConfigError(f"Missing configuration: {', '.join(missing)}")


def _selection_cache_key(
    user_id: uuid.UUID,
    spotify_track_id: str,
    selection_type: str,
    selected_text: str,
    context_line: str,
    language: str,
) -> str:
    raw = "|".join([str(user_id), spotify_track_id, selection_type, selected_text, context_line, language])
    return hashlib.sha256(raw.encode()).hexdigest()


def _check_rate_limit(user_id: uuid.UUID) -> None:
    settings = get_settings()
    now = datetime.now(UTC)
    window_start = now - timedelta(seconds=settings.flashcard_generate_rate_window_seconds)
    hits = [ts for ts in _rate_limit_buckets.get(user_id, []) if ts > window_start]
    if len(hits) >= settings.flashcard_generate_rate_limit:
        raise FlashcardRateLimitError("Flashcard generation rate limit exceeded")
    hits.append(now)
    _rate_limit_buckets[user_id] = hits


def _get_cached_draft(cache_key: str) -> FlashcardDraft | None:
    cached = _draft_cache.get(cache_key)
    if not cached:
        return None
    expires_at, draft = cached
    if datetime.now(UTC) > expires_at:
        _draft_cache.pop(cache_key, None)
        return None
    return draft


def _store_cached_draft(cache_key: str, draft: FlashcardDraft) -> None:
    _draft_cache[cache_key] = (datetime.now(UTC) + DRAFT_CACHE_TTL, draft)


async def load_track_context(
    session: AsyncSession,
    user_id: uuid.UUID,
    spotify_track_id: str,
) -> TrackContext | None:
    lyrics_result = await session.execute(
        select(TrackLyrics).where(
            TrackLyrics.spotify_track_id == spotify_track_id,
            TrackLyrics.status == "found",
        )
    )
    track_lyrics = lyrics_result.scalar_one_or_none()
    if track_lyrics is None:
        return None

    track_result = await session.execute(
        select(PlaylistTrack.name, PlaylistTrack.artists)
        .join(Playlist, Playlist.id == PlaylistTrack.playlist_id)
        .where(
            Playlist.user_id == user_id,
            PlaylistTrack.spotify_track_id == spotify_track_id,
        )
        .limit(1)
    )
    row = track_result.first()
    track_name = row.name if row else track_lyrics.track_name
    artist_name = ", ".join(row.artists) if row and row.artists else track_lyrics.artist_name

    return TrackContext(
        spotify_track_id=spotify_track_id,
        track_name=track_name,
        artist_name=artist_name,
        lyrics_body=track_lyrics.lyrics_body or "",
        lyrics_language=track_lyrics.lyrics_language,
    )


async def generate_flashcard_draft(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    spotify_track_id: str,
    selection_type: str,
    selected_text: str,
    context_line: str,
    language: str,
) -> FlashcardDraft:
    ensure_flashcard_services_configured()

    if selection_type not in SELECTION_TYPES:
        raise ValueError(f"selection_type must be one of: {', '.join(sorted(SELECTION_TYPES))}")

    selected_text = selected_text.strip()
    context_line = context_line.strip()
    if not selected_text or not context_line:
        raise ValueError("selected_text and context_line are required")

    language = validate_language_code(language)
    _check_rate_limit(user_id)

    cache_key = _selection_cache_key(
        user_id,
        spotify_track_id,
        selection_type,
        selected_text,
        context_line,
        language,
    )
    cached = _get_cached_draft(cache_key)
    if cached:
        logger.info("Returning cached flashcard draft for user %s", user_id)
        return cached

    track = await load_track_context(session, user_id, spotify_track_id)
    if track is None:
        raise LookupError("Track or lyrics not found")

    ai_data = await generate_flashcard_content(
        selection_type=selection_type,
        selected_text=selected_text,
        context_line=context_line,
        language=language,
        track_name=track.track_name,
        artist_name=track.artist_name,
        full_lyrics=track.lyrics_body,
    )

    front_word = str(ai_data.get("front_word") or selected_text).strip()
    reading = ai_data.get("reading")
    meaning = str(ai_data.get("meaning") or "").strip()
    example_lyric = str(ai_data.get("example_lyric") or context_line).strip()
    example_translation = str(ai_data.get("example_translation") or "").strip()
    notes = ai_data.get("notes")

    if not meaning or not example_translation:
        raise OpenAIError(status_code=503, message="OpenAI returned incomplete flashcard content")

    audio_prefix = f"flashcards/{user_id}/{cache_key[:16]}"
    word_tts = reading or front_word
    word_audio, example_audio, snippet_audio = await asyncio.gather(
        synthesize_speech(word_tts),
        synthesize_speech(example_lyric),
        synthesize_speech(context_line),
    )

    async def _maybe_upload(key: str, data: bytes) -> str | None:
        if not data:
            return None
        return await upload_audio(key=key, data=data)

    word_url, example_url, snippet_url = await asyncio.gather(
        _maybe_upload(f"{audio_prefix}/word.mp3", word_audio),
        _maybe_upload(f"{audio_prefix}/example.mp3", example_audio),
        _maybe_upload(f"{audio_prefix}/snippet.mp3", snippet_audio),
    )

    draft = FlashcardDraft(
        front_word=front_word,
        reading=reading,
        meaning=meaning,
        example_lyric=example_lyric,
        example_translation=example_translation,
        notes=notes,
        source={
            "spotify_track_id": spotify_track_id,
            "track_name": track.track_name,
            "artist_name": track.artist_name,
            "lyric_snippet_start_ms": None,
            "lyric_snippet_label": None,
        },
        audio={
            "word_url": word_url,
            "example_url": example_url,
            "snippet_url": snippet_url,
        },
    )
    _store_cached_draft(cache_key, draft)
    return draft
