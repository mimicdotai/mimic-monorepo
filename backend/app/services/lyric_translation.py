"""English translations of a track's lyric lines, generated once per track and cached for everyone."""

import asyncio
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import TrackLyrics, TrackLyricTranslation
from app.services.openai_client import OpenAIError, generate_lyric_line_translations
from app.services.translation import translate_texts, translation_provider_name

logger = logging.getLogger(__name__)

TARGET_LANGUAGE = "en"
PROMPT_VERSION = 1
MAX_UNIQUE_LINES = 240
MAX_TRANSLATION_CHARS = 300
RATE_LIMIT = 5
RATE_WINDOW = timedelta(seconds=60)
FAILURE_COOLDOWN = timedelta(seconds=60)

# The same characters JavaScript's \s and String.trim() treat as whitespace, so this key is
# identical to lyricLineKey() in mimic-expo/src/lib/lyrics/formatLyrics.ts.
_JS_WHITESPACE = re.compile("[\t\n\v\f\r    -     　﻿]+")
_LEGACY_FOOTER = re.compile(r"\s*\*+ This Lyrics is NOT for Commercial use \*+.*$", re.DOTALL)
# Kana, CJK ideographs, Hangul or Devanagari left in an "English" line means it was not translated.
_SOURCE_SCRIPT = re.compile("[぀-ヿ㐀-䶿一-鿿가-힣ऀ-ॿ]")


class LyricTranslationConfigError(Exception):
    pass


class LyricTranslationRateLimitError(Exception):
    pass


@dataclass
class LyricTranslationResult:
    spotify_track_id: str
    source_language: str | None
    status: str  # ready | same_language
    partial: bool
    lines: list[dict]
    cached: bool
    model_name: str | None
    created_at: datetime | None


_locks: dict[str, asyncio.Lock] = {}
_recent_failures: dict[str, datetime] = {}
_rate_limit_buckets: dict[uuid.UUID, list[datetime]] = {}


def lyric_line_key(line: str) -> str:
    return _JS_WHITESPACE.sub(" ", line).strip(" ")


def prepare_lyric_lines(lyrics_body: str) -> tuple[list[str], bool]:
    """Unique translatable lines in order of appearance, and whether the list was cut short."""
    body = _LEGACY_FOOTER.sub("", lyrics_body, count=1)
    lines: list[str] = []
    seen: set[str] = set()
    for raw in body.split("\n"):
        key = lyric_line_key(raw)
        if not key or key in seen or not any(char.isalnum() for char in key):
            continue
        seen.add(key)
        lines.append(key)
    return lines[:MAX_UNIQUE_LINES], len(lines) > MAX_UNIQUE_LINES


def _comparable(text: str) -> str:
    return "".join(char for char in text.casefold() if char.isalnum())


def _valid_translation(source: str, translation: str | None) -> str | None:
    if not isinstance(translation, str):
        return None
    text = lyric_line_key(translation)
    if not text or len(text) > MAX_TRANSLATION_CHARS or len(text) > max(120, 8 * len(source)):
        return None
    if _SOURCE_SCRIPT.search(text):
        return None
    return text


def _check_rate_limit(user_id: uuid.UUID) -> None:
    now = datetime.now(UTC)
    hits = [hit for hit in _rate_limit_buckets.get(user_id, []) if hit > now - RATE_WINDOW]
    if len(hits) >= RATE_LIMIT:
        raise LyricTranslationRateLimitError("Too many translations requested")
    hits.append(now)
    _rate_limit_buckets[user_id] = hits


async def _get_stored(session: AsyncSession, spotify_track_id: str) -> TrackLyricTranslation | None:
    result = await session.execute(
        select(TrackLyricTranslation)
        .where(
            TrackLyricTranslation.spotify_track_id == spotify_track_id,
            TrackLyricTranslation.target_language == TARGET_LANGUAGE,
        )
        .execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


def _result_from_row(
    row: TrackLyricTranslation,
    *,
    source_lines: list[str],
    source_language: str | None,
    partial: bool,
    cached: bool,
) -> LyricTranslationResult:
    stored = {item.get("source"): item.get("translation") for item in row.lines if isinstance(item, dict)}
    return LyricTranslationResult(
        spotify_track_id=row.spotify_track_id,
        source_language=source_language,
        status="ready",
        partial=partial,
        lines=[{"source": line, "translation": stored.get(line)} for line in source_lines],
        cached=cached,
        model_name=row.model_name,
        created_at=row.created_at,
    )


async def _translate(track: TrackLyrics, source_lines: list[str], source_language: str | None) -> list[dict]:
    numbered = [{"id": str(index), "text": line} for index, line in enumerate(source_lines, start=1)]
    by_id = {item["id"]: item["text"] for item in numbered}

    async def ask(items: list[dict]) -> dict[str, str]:
        raw = await generate_lyric_line_translations(
            track_name=track.track_name,
            artist_name=track.artist_name,
            lyrics_language=source_language,
            lines=items,
        )
        accepted: dict[str, str] = {}
        for line_id, text in raw.items():
            if line_id not in by_id:
                continue
            valid = _valid_translation(by_id[line_id], text)
            if valid is not None:
                accepted[line_id] = valid
        return accepted

    translations = await ask(numbered)
    missing = [item for item in numbered if item["id"] not in translations]
    if missing:
        logger.info("Translation for %s missed %d lines — asking once more", track.spotify_track_id, len(missing))
        translations.update(await ask(missing))
        missing = [item for item in numbered if item["id"] not in translations]

    if len(missing) > max(1, len(numbered) // 10):
        raise OpenAIError(status_code=502, message="OpenAI returned an incomplete translation")

    lines: list[dict] = []
    for item in numbered:
        text = translations.get(item["id"])
        # A line that comes back unchanged (already English, or only vocal sounds) needs no second row.
        if text is not None and _comparable(text) == _comparable(item["text"]):
            text = None
        lines.append({"source": item["text"], "translation": text})
    return lines


async def _machine_translate(source_lines: list[str], source_language: str | None) -> list[dict]:
    """Translate with a machine translation service (used when no AI key is configured)."""
    translated = await translate_texts(source_lines, source_language)
    missing = sum(1 for text in translated if text is None)
    if missing > max(1, len(source_lines) // 10):
        # Too patchy to keep: storing it would show gaps to everyone until the cache is cleared.
        raise OpenAIError(status_code=503, message="The translation service is unavailable or out of quota")

    lines: list[dict] = []
    for source, text in zip(source_lines, translated, strict=True):
        valid = _valid_translation(source, text)
        if valid is not None and _comparable(valid) == _comparable(source):
            valid = None
        lines.append({"source": source, "translation": valid})
    return lines


async def get_or_generate_lyric_translation(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    spotify_track_id: str,
) -> LyricTranslationResult:
    result = await session.execute(
        select(TrackLyrics).where(
            TrackLyrics.spotify_track_id == spotify_track_id,
            TrackLyrics.status == "found",
        )
    )
    track = result.scalar_one_or_none()
    if track is None or not track.lyrics_body:
        raise LookupError("Track lyrics not found")
    if not get_settings().lyrics_may_be_translated:
        # Also for translations made earlier: they are not shown either.
        raise LyricTranslationConfigError("Translations are turned off")

    language = (track.lyrics_language or "").strip().lower()
    source_language = None if language in {"", "und"} else language
    source_lines, partial = prepare_lyric_lines(track.lyrics_body)
    if not source_lines:
        raise LookupError("Track lyrics not found")

    if source_language == TARGET_LANGUAGE:
        return LyricTranslationResult(
            spotify_track_id=spotify_track_id,
            source_language=source_language,
            status="same_language",
            partial=False,
            lines=[],
            cached=True,
            model_name=None,
            created_at=None,
        )

    def is_current(row: TrackLyricTranslation | None) -> bool:
        if row is None or row.prompt_version != PROMPT_VERSION:
            return False
        stored_sources = {item.get("source") for item in row.lines if isinstance(item, dict)}
        return all(line in stored_sources for line in source_lines)

    stored = await _get_stored(session, spotify_track_id)
    if is_current(stored):
        return _result_from_row(
            stored, source_lines=source_lines, source_language=source_language, partial=partial, cached=True
        )

    settings = get_settings()
    use_ai = settings.ai_enabled_for("translation")

    failed_at = _recent_failures.get(spotify_track_id)
    if failed_at is not None and datetime.now(UTC) - failed_at < FAILURE_COOLDOWN:
        raise OpenAIError(status_code=502, message="Translation failed recently; try again shortly")

    _check_rate_limit(user_id)

    # Do not hold a database connection while the model works.
    await session.commit()

    lock = _locks.setdefault(spotify_track_id, asyncio.Lock())
    async with lock:
        # Another request may have finished the same translation while this one waited.
        stored = await _get_stored(session, spotify_track_id)
        if is_current(stored):
            return _result_from_row(
                stored, source_lines=source_lines, source_language=source_language, partial=partial, cached=True
            )
        await session.commit()

        try:
            if use_ai:
                lines = await _translate(track, source_lines, source_language)
            else:
                lines = await _machine_translate(source_lines, source_language)
        except OpenAIError:
            _recent_failures[spotify_track_id] = datetime.now(UTC)
            raise

        row = {
            "id": uuid.uuid4(),
            "spotify_track_id": spotify_track_id,
            "target_language": TARGET_LANGUAGE,
            "lines": lines,
            "prompt_version": PROMPT_VERSION,
            "model_name": settings.model_name if use_ai else translation_provider_name(source_language),
        }
        insert_stmt = insert(TrackLyricTranslation).values(**row)
        await session.execute(
            insert_stmt.on_conflict_do_update(
                constraint="uq_track_lyric_translations_track_target",
                set_={
                    "lines": insert_stmt.excluded.lines,
                    "prompt_version": insert_stmt.excluded.prompt_version,
                    "model_name": insert_stmt.excluded.model_name,
                },
            )
        )
        await session.commit()
        _recent_failures.pop(spotify_track_id, None)
        logger.info("Stored lyric translation for %s (%d lines)", spotify_track_id, len(lines))

        stored = await _get_stored(session, spotify_track_id)
        return _result_from_row(
            stored, source_lines=source_lines, source_language=source_language, partial=partial, cached=False
        )
