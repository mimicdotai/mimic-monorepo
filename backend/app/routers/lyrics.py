import asyncio
import logging
from datetime import datetime
from typing import Annotated, Literal

from fastapi.concurrency import run_in_threadpool
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.auth.deps import get_current_user
from app.db.models import TrackLyrics, User
from app.db.session import get_session
from app.services.lyric_translation import (
    TARGET_LANGUAGE,
    LyricTranslationConfigError,
    LyricTranslationRateLimitError,
    get_or_generate_lyric_translation,
)
from app.services.dictionary import entry_for_kind, entry_for_line, lookup_word, written_dictionary_form
from app.services.flashcard_generation import marked_words, meaning_beyond_spelling
from app.services.translation import translate_text
from app.services.expressions import Expression, expression_around, line_expressions
from app.services.lyric_tokens import SEGMENTED_LANGUAGES, japanese_word_kind, tokenize_lyrics
from app.services.lyrics import sync_user_lyrics, sync_user_lyrics_task
from app.services.openai_client import OpenAIError
from app.services.readings import japanese_reading, reading_for_card
from app.services.romanization import romanize_lyrics, romanized_selection
from app.services.translation import translate_word
from app.services.word_alignment import (
    MarkedTranslation,
    align_selection,
    locate_span,
    project_spans,
    refine_word_spans,
)
from app.services.word_types import (
    LANGUAGE_SECTIONS,
    japanese_word_keys,
    capitalised_inside_lines,
    fill_word_classes_task,
    is_looking_up,
    stored_words,
    lyric_word_keys,
)
from app.services.word_match import find_literal_match, find_translation_matches, has_content_word

from app.services.lyric_timing import line_timings  # noqa: E402

router = APIRouter(prefix="/lyrics", tags=["lyrics"])
logger = logging.getLogger(__name__)

SYNC_REQUEST_BUDGET_SECONDS = 45.0
MATCH_GLOSS_LIMIT = 10
# The word panel waits for this, so it is kept short; the line is remembered once answered.
EXPRESSION_TIMEOUT_SECONDS = 4.0
_expression_tasks: set[asyncio.Future] = set()


class LyricsResponse(BaseModel):
    spotify_track_id: str
    track_name: str
    artist_name: str
    lyrics_provider: str
    lyrics_body: str | None = None
    lyrics_language: str | None = None
    status: str
    synced_at: datetime | None = None
    # False: the lyrics may not be translated, so the app offers no translation.
    translation_available: bool = Field(default_factory=lambda: get_settings().lyrics_may_be_translated)


class LyricsSyncResponse(BaseModel):
    tracks_processed: int
    lyrics_found: int
    lyrics_missing: int
    lyrics_failed: int
    tracks_pending: int
    synced_at: str


class LyricLineTranslation(BaseModel):
    source: str
    translation: str | None = None


class LyricsTranslationResponse(BaseModel):
    spotify_track_id: str
    source_language: str | None = None
    target_language: str
    status: str
    partial: bool
    lines: list[LyricLineTranslation]
    # The song's title in English, when it could be translated and differs from the title.
    title_translation: str | None = None
    cached: bool
    model_name: str | None = None
    created_at: datetime | None = None


class LyricTokenResponse(BaseModel):
    text: str
    base: str
    reading: str | None = None
    tappable: bool
    content: bool = True
    # Word class for learners ("noun", "verb", "adjective", ...); None when it is not a word.
    kind: str | None = None
    # How easy the word is to look up; set for Chinese, whose dictionary is kept on the server.
    ease: str | None = None


class LyricLineTokens(BaseModel):
    source: str
    tokens: list[LyricTokenResponse]


class LyricsTokensResponse(BaseModel):
    spotify_track_id: str
    language: str | None = None
    lines: list[LyricLineTokens]


class WordMatchRequest(BaseModel):
    language: str = Field(min_length=2, max_length=16)
    word: str = Field(min_length=1, max_length=200)
    base_form: str | None = Field(default=None, max_length=200)
    translation: str | None = Field(default=None, max_length=2000)
    # The lyric line the word came from; helps pick the right sense of the word.
    line: str | None = Field(default=None, max_length=2000)
    # The line's text before the selection, which tells a repeated word apart.
    prefix: str | None = Field(default=None, max_length=2000)
    # "phrase" when several neighbouring words were selected together.
    kind: Literal["word", "phrase"] = "word"


class TextRange(BaseModel):
    start: int
    end: int


class WordMatchResponse(BaseModel):
    word: str
    # Echoed so an app can tell this answer really treated its selection as a phrase.
    kind: Literal["word", "phrase"] = "word"
    dictionary_form: str | None = None
    reading: str | None = None
    meaning: str | None = None
    highlights: list[TextRange]
    # The fixed expression the word is part of in this line ("de vez en cuando"), when its
    # meaning and highlights are the expression's.
    expression: str | None = None
    # The line in Latin letters as the app shows it, and where the selection sits in it.
    romanization_line: str | None = None
    romanization_highlights: list[TextRange] = []


async def _expression_of(
    line: str, word: str, prefix: str | None, translation: str, language: str
) -> tuple[Expression, list[dict]] | None:
    """The fixed expression the selected word belongs to, and where the translation says it."""
    if language in SEGMENTED_LANGUAGES or len(line.split()) < 3:
        return None
    span = locate_span(line, word, prefix)
    if span is None:
        return None
    # A slow answer is not thrown away: it finishes behind the scenes and is remembered, so
    # the next tap in this line has it at once.
    asking = asyncio.ensure_future(line_expressions(line, translation, language))
    _expression_tasks.add(asking)
    asking.add_done_callback(_expression_tasks.discard)
    try:
        expressions = await asyncio.wait_for(asyncio.shield(asking), EXPRESSION_TIMEOUT_SECONDS)
    except TimeoutError:
        return None
    except Exception:  # noqa: BLE001 - an extra; the word's own answer stands without it
        logger.warning("Line expressions failed", exc_info=True)
        return None
    found = expression_around(expressions, span[0], span[1])
    if found is None:
        return None
    try:
        marked = await align_selection(line, found.start, found.end, language)
    except Exception:  # noqa: BLE001
        marked = None
    return found, (project_spans(marked, translation) if marked else [])


@router.post("/word-match", response_model=WordMatchResponse)
async def match_word_in_translation(
    body: WordMatchRequest,
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Meaning of a selected lyric word or phrase, and where the line's English translation says it."""
    language = body.language.strip().lower()
    word = body.word.strip()
    is_phrase = body.kind == "phrase"
    lookup_form = word if is_phrase else ((body.base_form or "").strip() or word)
    line = (body.line or "").strip()
    translation = body.translation or ""

    async def dictionary_entry():
        entry = await lookup_word(lookup_form, language)
        if entry is None and lookup_form != word:
            entry = await lookup_word(word, language)
        if is_phrase and entry is not None and language == "ja":
            # Jisho answers with its closest entry, which may be for just one word of the phrase.
            whole_phrase = (entry.dictionary_form == word) or (
                entry.reading is not None and entry.reading in (word, japanese_reading(word))
            )
            return entry if whole_phrase else None
        if language == "ja" and not is_phrase:
            # Of words written the same, the kind of word sung here: に the particle, not 二 "two".
            entry = entry_for_kind(entry, japanese_word_kind(word, line or None))
        return entry

    async def marked_translation() -> MarkedTranslation | None:
        # Ask the translator itself which English words stand for the selection.
        if not line or not translation.strip():
            return None
        span = locate_span(line, word, body.prefix)
        if span is None:
            return None
        try:
            return await align_selection(line, span[0], span[1], language)
        except Exception:  # noqa: BLE001 - the underline is a nicety; never fail the look-up over it
            logger.exception("Word alignment failed")
            return None

    entry, marked = await asyncio.gather(dictionary_entry(), marked_translation())

    aligned = project_spans(marked, translation) if marked else []
    if entry is not None and entry.alternatives and not is_phrase:
        # Words written the same (そば: buckwheat, or "beside"): the one this line means, as
        # a card made from here would say.
        entry = entry_for_line(entry, marked_words(marked, word, language), translation)
    # Later dictionary senses are rare uses that mostly produce false matches.
    glosses = list(entry.glosses[:MATCH_GLOSS_LIMIT]) if entry else []
    meaning = entry.meaning if entry else None
    if aligned and not is_phrase:
        aligned = refine_word_spans(aligned, translation, glosses)
    # Without an answer from the translator, fall back to spotting the dictionary meanings.
    highlights = aligned or find_translation_matches(translation, glosses)
    if meaning is None and aligned:
        in_line = " … ".join(translation[item["start"] : item["end"]] for item in aligned)
        meaning = in_line if has_content_word(in_line) else None

    if meaning is None or (not highlights and translation):
        # Still nothing to show or to point at: ask how this text is rendered in this line.
        in_context = await translate_word(word, language, context=line or None)
        if in_context:
            if not highlights and translation:
                highlights = find_translation_matches(translation, [in_context])
            meaning = meaning or in_context

    expression = None
    if not is_phrase and line and translation.strip() and not find_translation_matches(translation, glosses):
        # The word's own meanings are nowhere in the translation: it may be one word of a
        # fixed expression, which is then what the line says.
        expression = await _expression_of(line, word, body.prefix, translation, language)
    if expression is not None:
        found, where = expression
        meaning = f"{found.meaning} ({found.text})"
        highlights = where or find_translation_matches(translation, [found.meaning]) or find_literal_match(
            translation, [found.meaning]
        )

    if not highlights and translation and meaning:
        # A meaning made only of small words ("do it") is invisible to the matchers above.
        highlights = find_literal_match(translation, [meaning])

    if meaning and not is_phrase and expression is None:
        # A translator that does not know the word spells it out ("Dogani"), which is no meaning.
        meaning = await meaning_beyond_spelling(meaning, word, line, language)

    reading = entry.reading if entry else None
    if reading is None and language == "zh":
        from app.services.chinese import chinese_reading

        reading = chinese_reading(word)
    if language == "ja" and not is_phrase:
        # The reading of the word as it is sung, not of its dictionary form: 忘れて is わすれて.
        reading = reading_for_card(word, reading, language) or japanese_reading(word)
    elif reading is None and language == "ja":
        reading = japanese_reading(lookup_form)

    romanized = await run_in_threadpool(romanized_selection, line, word, body.prefix, language) if line else None
    return WordMatchResponse(
        word=word,
        kind=body.kind,
        dictionary_form=written_dictionary_form(entry) or (lookup_form if lookup_form != word else None),
        reading=reading,
        meaning=meaning,
        highlights=[TextRange(**item) for item in highlights],
        expression=expression[0].text if expression else None,
        romanization_line=romanized[0] if romanized else None,
        romanization_highlights=[TextRange(start=start, end=end) for start, end in romanized[1]] if romanized else [],
    )


@router.get("/{spotify_track_id}/tokens", response_model=LyricsTokensResponse)
async def get_track_lyrics_tokens(
    spotify_track_id: str,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Japanese lyric lines split into words. Empty for other languages, which split on spaces."""
    result = await session.execute(
        select(TrackLyrics).where(TrackLyrics.spotify_track_id == spotify_track_id.strip())
    )
    lyrics = result.scalar_one_or_none()
    if lyrics is None or not lyrics.lyrics_body:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lyrics not found")
    # Off the event loop: splitting a whole song (and loading the dictionary the first time
    # after a restart) would otherwise hold up every other request meanwhile.
    lines = await run_in_threadpool(tokenize_lyrics, lyrics.lyrics_body, lyrics.lyrics_language)
    return LyricsTokensResponse(
        spotify_track_id=lyrics.spotify_track_id,
        language=lyrics.lyrics_language,
        lines=[LyricLineTokens(**line) for line in lines],
    )


class LyricLineRomanization(BaseModel):
    source: str
    text: str


class LyricsRomanizationResponse(BaseModel):
    spotify_track_id: str
    language: str | None = None
    lines: list[LyricLineRomanization]


@router.get("/{spotify_track_id}/romanization", response_model=LyricsRomanizationResponse)
async def get_track_lyrics_romanization(
    spotify_track_id: str,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Each lyric line in Latin letters. Empty for languages already written that way."""
    result = await session.execute(
        select(TrackLyrics).where(TrackLyrics.spotify_track_id == spotify_track_id.strip())
    )
    lyrics = result.scalar_one_or_none()
    if lyrics is None or not lyrics.lyrics_body:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lyrics not found")
    lines = await run_in_threadpool(romanize_lyrics, lyrics.lyrics_body, lyrics.lyrics_language)
    return LyricsRomanizationResponse(
        spotify_track_id=lyrics.spotify_track_id,
        language=lyrics.lyrics_language,
        lines=[LyricLineRomanization(**line) for line in lines],
    )


class LyricsWordTypesResponse(BaseModel):
    spotify_track_id: str
    language: str | None = None
    # Word class by word, keyed lower-cased without surrounding punctuation.
    kinds: dict[str, str] = {}
    # How easy each word is to look up: "clear", "several" (classes or meanings) or "unknown".
    ease: dict[str, str] = {}
    # How many words are still being looked up; ask again in a few seconds while above zero.
    pending: int = 0


@router.get("/{spotify_track_id}/word-types", response_model=LyricsWordTypesResponse)
async def get_track_word_types(
    spotify_track_id: str,
    background_tasks: BackgroundTasks,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Word classes for a song's lyrics, for languages whose lines the app splits on spaces.

    Japanese words carry their class in the tokens answer; here they only get their rating,
    keyed by dictionary form. Chinese is not answered here: its tokens carry both.
    """
    track_id = spotify_track_id.strip()
    result = await session.execute(select(TrackLyrics).where(TrackLyrics.spotify_track_id == track_id))
    lyrics = result.scalar_one_or_none()
    if lyrics is None or not lyrics.lyrics_body:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lyrics not found")
    language = (lyrics.lyrics_language or "").strip().lower()
    if language == "ja":
        # Ratings only, by dictionary form: the class of each word comes with the tokens.
        keys = await run_in_threadpool(japanese_word_keys, lyrics.lyrics_body)
    elif language in LANGUAGE_SECTIONS:
        keys = lyric_word_keys(lyrics.lyrics_body)
    else:
        return LyricsWordTypesResponse(spotify_track_id=track_id, language=lyrics.lyrics_language)
    known, ease, missing = await stored_words(session, language, keys)
    if missing and not is_looking_up(track_id):
        capitalised = frozenset(capitalised_inside_lines(lyrics.lyrics_body)) if language == "de" else frozenset()
        background_tasks.add_task(fill_word_classes_task, track_id, language, missing, capitalised)
    return LyricsWordTypesResponse(
        spotify_track_id=track_id,
        language=lyrics.lyrics_language,
        kinds=known,
        ease=ease,
        pending=len(missing),
    )


_title_translations: dict[tuple[str, str], str | None] = {}


async def _translated_title(session: AsyncSession, spotify_track_id: str, language: str | None) -> str | None:
    """The song's title in English; asked for once per title and then remembered."""
    row = await session.execute(
        select(TrackLyrics.track_name).where(TrackLyrics.spotify_track_id == spotify_track_id)
    )
    title = (row.scalars().first() or "").strip()
    if not title or not language:
        return None
    key = (language, title)
    if key not in _title_translations:
        try:
            translated = (await translate_text(title, language) or "").strip()
        except Exception:  # the title is an extra: the lyrics must still come back
            logger.warning("Title of %s could not be translated", spotify_track_id, exc_info=True)
            return None
        if not translated:
            return None  # not remembered, so it is tried again next time
        if len(_title_translations) > 5000:
            _title_translations.clear()
        _title_translations[key] = translated if translated.lower() != title.lower() else None
    return _title_translations[key]


@router.get("/{spotify_track_id}/translation", response_model=LyricsTranslationResponse)
async def get_track_lyrics_translation(
    spotify_track_id: str,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """English translation of each unique lyric line, generated once per track and then cached."""
    try:
        result = await get_or_generate_lyric_translation(
            session,
            current_user.id,
            spotify_track_id=spotify_track_id.strip(),
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except LyricTranslationConfigError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except LyricTranslationRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except OpenAIError as exc:
        # Only ever answer with our own gateway codes, never the model provider's status.
        code = exc.status_code if exc.status_code in {502, 503, 504} else status.HTTP_502_BAD_GATEWAY
        raise HTTPException(status_code=code, detail=exc.message) from exc

    title_translation = None
    if result.status != "same_language":
        title_translation = await _translated_title(session, result.spotify_track_id, result.source_language)

    return LyricsTranslationResponse(
        title_translation=title_translation,
        spotify_track_id=result.spotify_track_id,
        source_language=result.source_language,
        target_language=TARGET_LANGUAGE,
        status=result.status,
        partial=result.partial,
        lines=[LyricLineTranslation(**line) for line in result.lines],
        cached=result.cached,
        model_name=result.model_name,
        created_at=result.created_at,
    )


class LyricLineTiming(BaseModel):
    text: str
    start_ms: int


class LyricsTimingsResponse(BaseModel):
    spotify_track_id: str
    synced: bool
    lines: list[LyricLineTiming]


@router.get("/{spotify_track_id}/timings", response_model=LyricsTimingsResponse)
async def get_track_lyrics_timings(
    spotify_track_id: str,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """When each line is sung, for jumping to that moment. Empty when no timed lyrics exist."""
    result = await session.execute(
        select(TrackLyrics.lyrics_body, TrackLyrics.synced_lyrics).where(
            TrackLyrics.spotify_track_id == spotify_track_id
        )
    )
    row = result.first()
    timed = line_timings(row[0], row[1]) if row else []
    return LyricsTimingsResponse(
        spotify_track_id=spotify_track_id,
        synced=bool(timed),
        lines=[LyricLineTiming(text=text, start_ms=start_ms) for start_ms, text in timed],
    )


@router.get("/{spotify_track_id}", response_model=LyricsResponse)
async def get_track_lyrics(
    spotify_track_id: str,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    result = await session.execute(
        select(TrackLyrics).where(TrackLyrics.spotify_track_id == spotify_track_id)
    )
    lyrics = result.scalar_one_or_none()
    if lyrics is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lyrics not found")
    return lyrics


@router.post("/sync", response_model=LyricsSyncResponse)
async def sync_lyrics(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    logger.info("Manual lyrics sync requested by user %s", current_user.id)
    # The app waits on this call, so it does a bounded slice; the rest stays pending
    # (see tracks_pending) and is picked up by the next sync.
    return await sync_user_lyrics(session, current_user.id, max_seconds=SYNC_REQUEST_BUDGET_SECONDS)


@router.post("/sync/background", status_code=status.HTTP_202_ACCEPTED)
async def sync_lyrics_background(
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
):
    logger.info("Background lyrics sync requested by user %s", current_user.id)
    background_tasks.add_task(sync_user_lyrics_task, current_user.id)
    return {"status": "lyrics_sync_started"}
