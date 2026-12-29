import hashlib
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.data.supported_languages import validate_language_code
from app.services.dictionary_forms import BASE_FORM_LANGUAGES, base_form
from app.db.models import Playlist, PlaylistTrack, TrackLyrics
from app.services.dictionary import entry_for_kind, entry_for_line, first_sense, lookup_word, written_dictionary_form
from app.services.lyric_tokens import japanese_word_kind, tokenize_japanese_line
from app.services.openai_client import (
    OpenAIError,
    generate_flashcard_content,
    generate_line_note,
    generate_word_entry,
    generate_word_meaning,
)
from app.services.readings import japanese_reading, reading_for_card
from app.services.translation import translate_text, translate_word
from app.services.word_alignment import align_selection, locate_span
from app.services.word_match import find_translation_matches, has_content_word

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


def sung_word_base(word: str, line: str) -> str | None:
    """The dictionary form of a Japanese word as it is sung in this line, when it differs."""
    for token in tokenize_japanese_line(line):
        if token.text == word:
            return token.base if token.base and token.base != word else None
    return None


# Later dictionary senses are rare uses; the same cut-off the lyrics screen works with.
SENSE_LIMIT = 10
# Languages whose words are looked up by their dictionary form.
LEMMA_LANGUAGES = frozenset({"ja", "zh"})


async def word_in_line(word: str, line: str, language: str) -> str | None:
    """How the line's translation says this word ("Laisse la sienne" -> "Leave"), if it can be told."""
    span = locate_span(line, word)
    if span is None:
        return None
    try:
        marked = await align_selection(line, span[0], span[1], language)
    except Exception:  # noqa: BLE001 - the card is still made from the dictionary without it
        logger.exception("Word alignment failed")
        return None
    return marked_words(marked, word, language)


def marked_words(marked, word: str, language: str) -> str | None:
    """The words the translator marked as standing for ``word``, when they can be trusted."""
    if marked is None:
        return None
    pieces = [marked.text[start:end].strip() for start, end in marked.spans]
    if len(pieces) > 1 and not all(has_content_word(piece) for piece in pieces):
        # Scattered small words ("A … Long" for いつ) are a mark gone astray, not a meaning.
        return None
    said = " … ".join(pieces).strip(" .,!?;:\"'")
    if is_transliteration(said, word, language):
        return None  # the translator only spelled the word out ("Dogani"): that says nothing
    return said if has_content_word(said) else None


def sense_for_line(
    glosses: tuple[str, ...], first: str, said: str | None, *, trust_dictionary: bool = False
) -> str:
    """The meaning for a card: the dictionary sense this line uses, not simply the first one.

    A word can be two words in the dictionary: "laisse" is a leash, and also "leave" from
    "laisser". The translated line says which one was sung. When no dictionary sense agrees
    with the line, the line's own wording is the meaning.

    ``trust_dictionary`` is for an entry known to be the word's own (looked up by its
    dictionary form): then a line that agrees with no sense is a mark gone astray ("still" for
    する in "you can still get hurt"), and the first sense stays.
    """
    if not said:
        return first
    if find_translation_matches(said, [first]):
        return first
    for gloss in glosses[:SENSE_LIMIT]:
        if find_translation_matches(said, [gloss]):
            return first_sense(gloss)
    return first if trust_dictionary else said


def sense_in_translation(glosses: tuple[str, ...], first: str, translation: str) -> str:
    """The dictionary sense the translated line uses, for languages the translator cannot mark.

    Without a mark on the word itself (Nepali), the whole translated line is the evidence:
    the first sense stays unless the line agrees with a later one and not with it.
    """
    if not translation or find_translation_matches(translation, [first]):
        return first
    for gloss in glosses[:SENSE_LIMIT]:
        if find_translation_matches(translation, [gloss]):
            return first_sense(gloss)
    return first


def is_transliteration(meaning: str, word: str, language: str) -> bool:
    """Whether the "meaning" is only the word written in Latin letters ("Dogani" for 도가니),
    which is what a translator gives back for a word it does not know."""
    from app.services.romanization import romanize_card

    romanized = romanize_card(word, None, language)
    if not romanized:
        return False

    def letters(text: str) -> str:
        return "".join(char for char in text.lower() if char.isalpha())

    return bool(letters(meaning)) and letters(meaning) == letters(romanized)


_rescued: dict[tuple[str, str], str] = {}


async def meaning_beyond_spelling(meaning: str, word: str, line: str, language: str) -> str:
    """The meaning, unless it is only the word spelled out: then the dictionary is asked, and
    after it the AI model when one is set up. Given back as it was when neither knows better."""
    if not is_transliteration(meaning, word, language):
        return meaning
    key = (language, word)
    if key in _rescued:
        return _rescued[key]
    entry = await lookup_word(word, language)
    better = entry.meaning if entry is not None else None
    if (not better or is_transliteration(better, word, language)) and get_settings().ai_enabled_for("notes"):
        better = await generate_word_meaning(word=word, line=line, language=language)
    if not better or is_transliteration(better, word, language):
        return meaning  # not remembered: the dictionary may answer next time
    if len(_rescued) >= 5000:
        _rescued.clear()
    _rescued[key] = better
    return better


LINE_NOTE_LABEL = "In this line: "


def with_line_note(notes: str | None, line_note: str) -> str:
    """The card's notes with the "meaning in this line" note added on a line of its own."""
    kept = [line for line in (notes or "").splitlines() if line.strip() and not line.startswith(LINE_NOTE_LABEL)]
    return "\n".join([*kept, f"{LINE_NOTE_LABEL}{line_note}"])


def ensure_flashcard_services_configured() -> None:
    """Nothing is required: without an AI key, cards are filled from dictionaries and translation."""


async def _dictionary_flashcard_content(
    *,
    selection_type: str,
    selected_text: str,
    context_line: str,
    language: str,
) -> dict:
    """Fill a card without an AI model. Any part that cannot be found is left for the user."""
    reading = japanese_reading(selected_text) if language == "ja" else None
    front_word = selected_text
    if language == "zh":
        from app.services.chinese import chinese_reading

        reading = chinese_reading(selected_text)
    notes: str | None = None

    if selection_type == "word":
        # A sung form ("置いて") is looked up by its dictionary form ("置く"), the same way
        # the lyrics screen does. Looked up as sung it can land on another word that
        # happens to sound the same.
        base = sung_word_base(selected_text, context_line) if language == "ja" else None
        if language in BASE_FORM_LANGUAGES:
            # The word is carded without its particle or case ending (낭만을 -> 낭만).
            stem = await base_form(selected_text, language)
            base = stem if stem != selected_text else None
        said = await word_in_line(selected_text, context_line, language)
        example_translation = await translate_text(context_line, language) or ""
        # Of several words written the same, the one that was sung: first by the kind of word
        # it is in the line (に the particle, not 二 "two"), then by what the line means
        # (そば: buckwheat, or "beside").
        kind = japanese_word_kind(selected_text, context_line) if language == "ja" else None
        base_entry = entry_for_line(
            entry_for_kind(await lookup_word(base, language) if base else None, kind),
            said,
            example_translation,
        )
        entry = base_entry or entry_for_line(
            entry_for_kind(await lookup_word(selected_text, language), kind), said, example_translation
        )

        # Japanese and Chinese words, and words reduced to their dictionary form, are looked up
        # as the word itself, so the entry is trusted over a doubtful mark in the translation.
        own_entry = language in LEMMA_LANGUAGES or base_entry is not None

        def sense(found) -> str:
            if said:
                return sense_for_line(found.glosses, found.first_sense, said, trust_dictionary=own_entry)
            return sense_in_translation(found.glosses, found.first_sense, example_translation)

        # Where the dictionary has nothing, only points at another form, or disagrees with the
        # line (자라고 cut down to 자, "ruler"), the model says what the word is.
        from app.services.word_meanings import ai_meanings_enabled, is_form_pointer, plausible_base

        looked_up = base_entry or entry
        from_model = None
        if ai_meanings_enabled(language) and (
            looked_up is None
            or is_form_pointer(looked_up.meaning)
            or (
                said
                and said.casefold() != looked_up.first_sense.casefold()
                and sense_for_line(looked_up.glosses, looked_up.first_sense, said) == said
            )
        ):
            from_model = await generate_word_entry(
                word=selected_text,
                line=context_line,
                line_translation=example_translation,
                language=language,
                dictionary=looked_up.meaning if looked_up else None,
            )

        if from_model is not None:
            meaning = from_model["meaning"]
            model_base = plausible_base(selected_text, from_model["base"])
            if model_base and language in BASE_FORM_LANGUAGES:
                front_word = model_base
            elif model_base:
                notes = f"Dictionary form: {model_base}"
        elif language in BASE_FORM_LANGUAGES and base:
            front_word = base
            found = base_entry or entry
            meaning = sense(found) if found else (
                said or await translate_word(selected_text, language, context=context_line) or ""
            )
        elif base_entry is not None:
            meaning = sense(base_entry)
            # The reading stays that of the form on the card, not of the dictionary form.
            notes = f"Dictionary form: {written_dictionary_form(base_entry) or base}"
        elif entry is not None:
            meaning = sense(entry)
            # The entry may be the dictionary form's (忘れる for 忘れて): its reading is not the card's.
            reading = reading_for_card(selected_text, entry.reading, language) or reading
            form = written_dictionary_form(entry)
            if form and form != selected_text:
                notes = f"Dictionary form: {form}"
        else:
            # Not in the dictionary (a Spanish "porque" in a French song): what the translated
            # line says for it is what the lyrics screen shows, so the card says the same.
            meaning = said or await translate_word(selected_text, language, context=context_line) or ""
    elif selected_text.strip() != context_line.strip():
        # A few words picked out of a line: translate them in the light of the whole line.
        meaning = (
            await translate_word(selected_text, language, context=context_line)
            or await translate_text(selected_text, language)
            or ""
        )
        example_translation = await translate_text(context_line, language) or ""
    else:
        meaning = await translate_text(selected_text, language) or ""
        example_translation = meaning

    return {
        "front_word": front_word,
        "reading": reading,
        "meaning": meaning,
        "example_lyric": context_line,
        "example_translation": example_translation,
        "notes": notes,
    }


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


def check_generate_rate_limit(user_id: uuid.UUID) -> None:
    """Count one request against the learner's limit; raises when it is used up."""
    _check_rate_limit(user_id)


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
    track: TrackContext | None = None,
    rate_limited: bool = True,
) -> FlashcardDraft:
    """A filled-in card for the selection. With ``track`` given the database is not read,
    so several drafts of one song can be made at the same time."""
    ensure_flashcard_services_configured()

    if selection_type not in SELECTION_TYPES:
        raise ValueError(f"selection_type must be one of: {', '.join(sorted(SELECTION_TYPES))}")

    selected_text = selected_text.strip()
    context_line = context_line.strip()
    if not selected_text or not context_line:
        raise ValueError("selected_text and context_line are required")

    language = validate_language_code(language)
    if rate_limited:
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

    if track is None:
        track = await load_track_context(session, user_id, spotify_track_id)
    if track is None:
        raise LookupError("Track or lyrics not found")

    use_ai = get_settings().ai_enabled_for("cards")
    if use_ai:
        ai_data = await generate_flashcard_content(
            selection_type=selection_type,
            selected_text=selected_text,
            context_line=context_line,
            language=language,
            track_name=track.track_name,
            artist_name=track.artist_name,
            full_lyrics=track.lyrics_body,
        )
    else:
        ai_data = await _dictionary_flashcard_content(
            selection_type=selection_type,
            selected_text=selected_text,
            context_line=context_line,
            language=language,
        )

    front_word = str(ai_data.get("front_word") or selected_text).strip()
    if use_ai and language in BASE_FORM_LANGUAGES and selection_type == "word":
        front_word = await base_form(selected_text, language)
    reading = ai_data.get("reading")
    meaning = str(ai_data.get("meaning") or "").strip()
    example_lyric = str(ai_data.get("example_lyric") or context_line).strip()
    example_translation = str(ai_data.get("example_translation") or "").strip()
    notes = ai_data.get("notes")

    if use_ai and (not meaning or not example_translation):
        raise OpenAIError(status_code=503, message="OpenAI returned incomplete flashcard content")

    if selection_type == "word" and is_transliteration(meaning, front_word, language):
        # The word spelled out in Latin letters is no meaning: the dictionary is asked instead.
        meaning = await meaning_beyond_spelling(meaning, front_word, context_line, language)

    if selection_type == "word" and meaning and get_settings().ai_enabled_for("notes"):
        # Slang and idioms: what the word means in this line, beside its dictionary meaning.
        line_note = await generate_line_note(
            word=front_word,
            meaning=meaning,
            line=context_line,
            line_translation=example_translation,
            language=language,
            track_name=track.track_name,
            artist_name=track.artist_name,
        )
        if line_note:
            notes = with_line_note(notes if not use_ai else None, line_note)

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
        # The app reads cards aloud with the phone's own voice, so no audio files are made.
        audio={
            "word_url": None,
            "example_url": None,
            "snippet_url": None,
        },
    )
    if meaning:
        # An incomplete draft is not kept, so asking again retries the look-ups.
        _store_cached_draft(cache_key, draft)
    return draft
