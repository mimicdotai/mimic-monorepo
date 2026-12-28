import asyncio
import logging
import time
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.auth.deps import get_current_user
from app.data.supported_languages import validate_language_code
from app.db.models import User, WordType
from app.db.models.flashcard import Flashcard
from app.db.session import async_session_factory, get_session
from app.services.dictionary import _cache as _meaning_cache
from app.services.dictionary import distinct_senses, entry_for_kind, lookup_word
from app.services import japanese_dictionary
from app.services.flashcard_generation import is_transliteration
from app.services.romanization import romanize_card
from app.services.song_dictionary import (
    MAX_SONGS_PER_WORD,
    DictionaryWord,
    SongLyrics,
    build_dictionary,
)
from app.services.tracks import list_user_tracks_with_lyrics
from app.services.translation import translate_texts
from app.services.word_meanings import ai_meanings_enabled, fill_meanings, is_form_pointer, stored_meanings

router = APIRouter(prefix="/dictionary", tags=["dictionary"])
logger = logging.getLogger(__name__)

CACHE_SECONDS = 600
MAX_CACHED_USERS = 200
WARM_MEANINGS = 40
WARM_SPACING_SECONDS = 0.6

# (user, language) -> (built at, signature of the songs, words, songs by id)
_built: dict[tuple[uuid.UUID, str], tuple[float, tuple, list[DictionaryWord], dict[str, SongLyrics]]] = {}
_warming: set[str] = set()


class KanjiResponse(BaseModel):
    kanji: str
    meanings: list[str]
    # Readings borrowed from Chinese, and native ones (the part after the dot is written in kana).
    on: list[str]
    kun: list[str]
    # School year it is taught in Japan (1-6), 8 for the rest of the everyday kanji; None beyond.
    grade: int | None = None
    strokes: int | None = None


class KanjiListResponse(BaseModel):
    kanji: list[KanjiResponse]


class DictionaryWordResponse(BaseModel):
    word: str
    key: str
    romanization: str | None = None
    kind: str | None = None
    # A short meaning when one is already known; the word's own page always asks for it.
    meaning: str | None = None
    songs: int
    lines: int
    saved: bool = False


class DictionaryResponse(BaseModel):
    language: str
    total_songs: int
    total_words: int
    words: list[DictionaryWordResponse]


class DictionarySong(BaseModel):
    spotify_track_id: str
    name: str
    artists: list[str]
    lines: list[str]
    # The word as it is sung in each line, in the same order as ``lines``.
    sung: list[str] = []


class DictionaryWordPage(BaseModel):
    word: str
    key: str
    language: str
    romanization: str | None = None
    kind: str | None = None
    meaning: str | None = None
    songs: int
    lines: int
    saved: bool = False
    # The dictionary form, when the word is sung in another form (있다 for 있어).
    base: str | None = None
    found_in: list[DictionarySong]


def _language(user: User, language: str | None) -> str:
    chosen = language or user.preferred_language
    if not chosen:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No language chosen")
    try:
        return validate_language_code(chosen)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


async def _dictionary(
    session: AsyncSession, user: User, language: str
) -> tuple[list[DictionaryWord], dict[str, SongLyrics]]:
    rows = await list_user_tracks_with_lyrics(session, user.id, language=language)
    signature = (len(rows), sum(len(row.lyrics_body) for row in rows))
    cached = _built.get((user.id, language))
    if cached and cached[1] == signature and time.monotonic() - cached[0] < CACHE_SECONDS:
        return cached[2], cached[3]

    songs = [SongLyrics(row.spotify_track_id, row.name, list(row.artists or []), row.lyrics_body) for row in rows]
    kinds: dict[str, str] = {}
    if songs:
        found = await session.execute(
            select(WordType.word, WordType.kind).where(WordType.language == language, WordType.kind.is_not(None))
        )
        kinds = {word: kind for word, kind in found.all()}
    words = await run_in_threadpool(build_dictionary, songs, language, kinds)
    by_id = {song.spotify_track_id: song for song in songs}
    if len(_built) >= MAX_CACHED_USERS:
        _built.clear()
    _built[(user.id, language)] = (time.monotonic(), signature, words, by_id)
    return words, by_id


async def _card_meanings(session: AsyncSession, user: User, language: str) -> dict[str, str]:
    rows = await session.execute(
        select(Flashcard.front_word, Flashcard.meaning).where(
            Flashcard.user_id == user.id, Flashcard.language == language, Flashcard.selection_type == "word"
        )
    )
    return {front.strip().lower(): meaning for front, meaning in rows.all()}


def _known_meaning(
    word: DictionaryWord, language: str, cards: dict[str, str], stored: dict | None = None
) -> str | None:
    on_card = cards.get(word.word.lower()) or cards.get(word.key)
    if on_card:
        return on_card
    kept = (stored or {}).get(word.word)
    if kept is not None:
        return kept.meaning
    entry = _meaning_cache.get((language, word.word))
    if language == "ja":
        # Of words written the same, the kind of word it is in the songs (もの the thing).
        entry = entry_for_kind(entry, word.kind)
    if entry is not None and not is_form_pointer(entry.meaning):
        return entry.first_sense
    return _translated.get((language, word.word))


_filling: set[str] = set()


async def _fill_from_model(words: list[str], language: str) -> None:
    """Ask the model, in the background, for the listed words it has not been asked about."""
    try:
        async with async_session_factory() as session:
            await fill_meanings(session, language, words)
    except Exception:  # noqa: BLE001 - the list works with translated meanings meanwhile
        logger.warning("Filling word meanings failed (%s)", language, exc_info=True)
    finally:
        _filling.discard(language)


# Quick translations of words no dictionary entry is known for yet, so every row has a meaning.
_translated: dict[tuple[str, str], str | None] = {}
MAX_TRANSLATED = 50000


def usable_translation(translated: str | None, word: str, language: str) -> str | None:
    """A translated word, unless it came back unchanged or only spelled out in Latin letters."""
    text = (translated or "").strip()
    if not text or text.casefold() == word.strip().casefold() or is_transliteration(text, word, language):
        return None
    return text.rstrip(".").lower() if text.istitle() or text.islower() else text.rstrip(".")


async def _translate_missing(
    words: list[DictionaryWord], language: str, cards: dict[str, str], stored: dict | None = None
) -> None:
    """Translate, in one request, the listed words that have no meaning yet."""
    missing = [
        w.word
        for w in words
        if _known_meaning(w, language, cards, stored) is None and (language, w.word) not in _translated
    ]
    if not missing:
        return
    results = await translate_texts(missing, language)
    if all(item is None for item in results):
        return  # the service is down: ask again next time
    if len(_translated) >= MAX_TRANSLATED:
        _translated.clear()
    for word, translated in zip(missing, results):
        _translated[(language, word)] = usable_translation(translated, word, language)


async def _warm_meanings(words: list[str], language: str) -> None:
    """Look the top words up one by one, so their meanings are there the next time the list opens."""
    try:
        for word in words:
            await lookup_word(word, language)
            await asyncio.sleep(WARM_SPACING_SECONDS)
    except Exception:  # noqa: BLE001 - the list works without meanings
        logger.warning("Warming dictionary meanings failed (%s)", language, exc_info=True)
    finally:
        _warming.discard(language)


@router.get("/kanji", response_model=KanjiListResponse)
async def kanji_of_a_word(
    user: Annotated[User, Depends(get_current_user)],
    text: Annotated[str, Query(min_length=1, max_length=64)],
) -> KanjiListResponse:
    """What each kanji in a Japanese word means and how it is read (from KANJIDIC)."""
    found = await run_in_threadpool(japanese_dictionary.kanji_in, text)
    return KanjiListResponse(kanji=[KanjiResponse(**item) for item in found])


@router.get("", response_model=DictionaryResponse)
async def get_dictionary(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    language: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> DictionaryResponse:
    """The words sung most in the learner's songs of this language."""
    chosen = _language(user, language)
    words, songs = await _dictionary(session, user, chosen)
    cards = await _card_meanings(session, user, chosen)
    top = words[:limit]
    stored = await stored_meanings(session, chosen, [w.word for w in top]) if ai_meanings_enabled(chosen) else {}
    await _translate_missing(top, chosen, cards, stored)
    if ai_meanings_enabled(chosen) and chosen not in _filling:
        unasked = [w.word for w in top if w.word not in stored or stored[w.word].kind is None]
        if unasked:
            _filling.add(chosen)
            asyncio.create_task(_fill_from_model(unasked, chosen))

    unknown = [w.word for w in top[:WARM_MEANINGS] if (chosen, w.word) not in _meaning_cache]
    if unknown and chosen not in _warming:
        _warming.add(chosen)
        asyncio.create_task(_warm_meanings(unknown, chosen))

    return DictionaryResponse(
        language=chosen,
        total_songs=len(songs),
        total_words=len(words),
        words=[
            DictionaryWordResponse(
                word=w.word,
                key=w.key,
                romanization=romanize_card(w.word, None, chosen),
                kind=w.kind or (stored[w.word].kind if w.word in stored else None),
                meaning=_known_meaning(w, chosen, cards, stored),
                songs=w.songs,
                lines=w.lines,
                saved=w.word.lower() in cards or w.key in cards,
            )
            for w in top
        ],
    )


@router.get("/word", response_model=DictionaryWordPage)
async def get_dictionary_word(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    word: Annotated[str, Query(min_length=1, max_length=200)],
    language: Annotated[str | None, Query()] = None,
) -> DictionaryWordPage:
    """One word of the dictionary: its meaning and the songs and lines it is sung in."""
    chosen = _language(user, language)
    words, songs = await _dictionary(session, user, chosen)
    wanted = word.strip()
    entry = next((w for w in words if w.key == wanted or w.word == wanted or w.key == wanted.lower()), None)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Word not found in your songs")
    cards = await _card_meanings(session, user, chosen)
    kept = (await stored_meanings(session, chosen, [entry.word])).get(entry.word) if ai_meanings_enabled(chosen) else None
    base = kept.base if kept is not None else None
    if kept is not None:
        meaning = kept.meaning
    else:
        # The word's own page has room for every sense, not only the first one the list shows.
        looked_up = await lookup_word(entry.word, chosen)
        if chosen == "ja":
            looked_up = entry_for_kind(looked_up, entry.kind)
        usable = looked_up is not None and not is_form_pointer(looked_up.meaning)
        if usable:
            # Words written the same are different words: each one's senses are listed.
            meaning = distinct_senses([each.meaning for each in (looked_up, *looked_up.alternatives)])
        else:
            meaning = _known_meaning(entry, chosen, cards)
    found_in = [
        DictionarySong(
            spotify_track_id=track_id,
            name=songs[track_id].name,
            artists=songs[track_id].artists,
            lines=lines,
            sung=[entry.sung.get(line, entry.word) for line in lines],
        )
        for track_id, lines in list(entry.found.items())[:MAX_SONGS_PER_WORD]
        if track_id in songs
    ]
    return DictionaryWordPage(
        word=entry.word,
        key=entry.key,
        language=chosen,
        romanization=romanize_card(entry.word, None, chosen),
        kind=entry.kind or (kept.kind if kept is not None else None),
        meaning=meaning,
        base=base,
        songs=entry.songs,
        lines=entry.lines,
        saved=entry.word.lower() in cards or entry.key in cards,
        found_in=found_in,
    )
