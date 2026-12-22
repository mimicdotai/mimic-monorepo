"""Older word cards are retitled with the dictionary form of their word.

Cards made before the server took particles and case endings off (낭만을, evde) still carry
the word as it was sung. Each start, those cards are looked up once more and renamed. Only a
title that still stands in the card's own lyric line is touched, so a title the user typed
themselves is left alone.
"""

import asyncio
import logging
import re
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.flashcard import Flashcard
from app.services.dictionary_forms import BASE_FORM_LANGUAGES, base_forms
from app.services.dictionary import (
    CHECKED_BY_HAND,
    entry_for_kind,
    entry_for_line,
    first_sense,
    lookup_word,
    written_dictionary_form,
)
from app.services.flashcard_generation import (
    LEMMA_LANGUAGES,
    is_transliteration,
    meaning_beyond_spelling,
)
from app.services.word_match import find_literal_match, find_translation_matches
from app.services.romanization import ROMANIZED_LANGUAGES

logger = logging.getLogger(__name__)

# Cards made after this already get their dictionary form when they are made.
MADE_BEFORE = datetime(2027, 1, 15, tzinfo=UTC)
BATCH_SIZE = 40
_PUNCTUATION = ".,;:!?…\"'“”‘’()[]~-、。！？"


def sung_as_titled(card: Flashcard) -> bool:
    """Whether the title is one word standing in the card's lyric line as it is."""
    title = card.front_word.strip()
    sung = [word.strip(_PUNCTUATION) for word in card.example_lyric.split()]
    return bool(title) and " " not in title and title in sung


async def retitle_old_cards(session: AsyncSession) -> int:
    """Rename older word cards to their dictionary form. Returns how many were renamed."""
    rows = await session.execute(
        select(Flashcard).where(
            Flashcard.selection_type == "word",
            Flashcard.language.in_(BASE_FORM_LANGUAGES),
            Flashcard.created_at < MADE_BEFORE,
        )
    )
    cards = [card for card in rows.scalars().all() if sung_as_titled(card)]
    renamed = 0
    for language in sorted({card.language for card in cards}):
        in_language = [card for card in cards if card.language == language]
        for start in range(0, len(in_language), BATCH_SIZE):
            batch = in_language[start : start + BATCH_SIZE]
            bases = await base_forms([card.front_word.strip() for card in batch], language)
            for card in batch:
                base = bases.get(card.front_word.strip())
                if base and base != card.front_word.strip():
                    card.front_word = base
                    renamed += 1
    if renamed:
        await session.commit()
        logger.info("Retitled %d older cards with their dictionary form", renamed)
    return renamed


async def repair_spelled_out_meanings(session: AsyncSession) -> int:
    """Give a real meaning to word cards whose meaning is only the word in Latin letters
    ("Dogani" for 도가니). Returns how many were repaired."""
    rows = await session.execute(
        select(Flashcard).where(
            Flashcard.selection_type == "word",
            Flashcard.language.in_(ROMANIZED_LANGUAGES),
        )
    )
    repaired = 0
    for card in rows.scalars().all():
        if not is_transliteration(card.meaning, card.front_word, card.language):
            continue
        word = card.front_word.strip()
        better = await meaning_beyond_spelling(card.meaning, word, card.example_lyric, card.language)
        if better != card.meaning:
            card.meaning = better
            repaired += 1
    if repaired:
        await session.commit()
        logger.info("Gave %d cards a meaning in place of the word spelled out", repaired)
    return repaired


# Cards made after this already keep the dictionary meaning when the line disagrees with it.
MISMARKED_BEFORE = datetime(2027, 1, 15, tzinfo=UTC)
LOOKUP_SPACING_SECONDS = 0.5
_DICTIONARY_FORM = re.compile(r"^Dictionary form: (.+)$", re.MULTILINE)


def taken_from_line(meaning: str, translation: str | None) -> bool:
    """Whether the meaning is a short piece of the translated line, word for word."""
    text = meaning.strip()
    if not text or not translation or len(text.split()) > 3:
        return False
    return re.search(rf"(?<!\w){re.escape(text)}(?!\w)", translation, re.IGNORECASE) is not None


async def repair_mismarked_meanings(session: AsyncSession) -> int:
    """Give the dictionary meaning to word cards whose meaning was picked from the wrong place
    in the translated line ("still" for する). Only a meaning that stands in the card's own
    translated line and agrees with nothing the dictionary says is replaced, so a meaning the
    user typed themselves is left alone. Returns how many were repaired."""
    rows = await session.execute(
        select(Flashcard).where(
            Flashcard.selection_type == "word",
            Flashcard.language.in_(LEMMA_LANGUAGES | BASE_FORM_LANGUAGES),
            Flashcard.created_at < MISMARKED_BEFORE,
        )
    )
    repaired = 0
    for card in rows.scalars().all():
        if not taken_from_line(card.meaning, card.example_translation):
            continue
        noted = _DICTIONARY_FORM.search(card.notes or "")
        word = (noted.group(1) if noted else card.front_word).strip()
        entry = await lookup_word(word, card.language)
        await asyncio.sleep(LOOKUP_SPACING_SECONDS)
        if entry is None or not entry.first_sense:
            continue
        glosses = [entry.meaning, *entry.glosses]
        if find_translation_matches(card.meaning, glosses) or find_literal_match(card.meaning, glosses):
            continue  # the dictionary agrees with the card
        card.meaning = entry.first_sense
        repaired += 1
    if repaired:
        await session.commit()
        logger.info("Gave %d cards their dictionary meaning in place of a stray word", repaired)
    return repaired


# Cards made before the line was used to tell apart words written the same: first by what
# the line means, later also by the kind of word it is in the line.
HOMOGRAPH_BEFORE = datetime(2027, 1, 5, tzinfo=UTC)
_KANA_ONLY = re.compile(r"[ぁ-ゖァ-ヺー]+")


async def repair_homograph_meanings(session: AsyncSession) -> int:
    """Give Japanese word cards the meaning of the word that was sung, where the dictionary's
    first entry was another word written the same (そば as "buckwheat" in "by your side", に
    as "two" where it is the particle).

    Only words written in kana can be two words, and only a meaning that came from that first
    entry is replaced, so a meaning the user typed themselves is left alone. Returns how many
    were repaired."""
    from app.services.flashcard_generation import sense_in_translation
    from app.services.lyric_tokens import japanese_word_kind

    rows = await session.execute(
        select(Flashcard).where(
            Flashcard.selection_type == "word",
            Flashcard.language == "ja",
            Flashcard.created_at < HOMOGRAPH_BEFORE,
        )
    )
    repaired = 0
    for card in rows.scalars().all():
        word = (card.front_word or "").strip()
        if not _KANA_ONLY.fullmatch(word):
            continue
        entry = await lookup_word(word, "ja")
        await asyncio.sleep(LOOKUP_SPACING_SECONDS)
        if entry is None or not entry.alternatives:
            continue
        # What the card was made from: the dictionary's own first entry. Where the word now
        # has a meaning checked by hand (かも: "maybe", not 鴨, "duck"), that entry stands
        # first among the others.
        first = entry.alternatives[0] if entry.source == CHECKED_BY_HAND else entry
        senses = [*first.meaning.split("; "), *first.glosses]
        from_first = {first.first_sense, *senses, *(first_sense(sense) for sense in senses)}
        if card.meaning.strip() not in from_first:
            continue
        of_kind = entry_for_kind(entry, japanese_word_kind(word, card.example_lyric))
        chosen = entry_for_line(of_kind, None, card.example_translation)
        if chosen is None or (chosen.dictionary_form, chosen.meaning) == (first.dictionary_form, first.meaning):
            continue
        card.meaning = sense_in_translation(chosen.glosses, chosen.first_sense, card.example_translation or "")
        if first.dictionary_form and card.notes:
            was = f"Dictionary form: {first.dictionary_form}"
            now = written_dictionary_form(chosen)
            if now in (None, word):
                # The word is its own dictionary form (に the particle): nothing to note.
                kept = [line for line in card.notes.splitlines() if line.strip() != was]
                card.notes = "\n".join(kept) or None
            else:
                card.notes = card.notes.replace(was, f"Dictionary form: {now}")
        repaired += 1
    if repaired:
        await session.commit()
        logger.info("Gave %d cards the meaning of the word that was sung", repaired)
    return repaired
