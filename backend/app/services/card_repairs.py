"""Saved cards that still show the dictionary as it was read before, given what it says now.

Until the look-up was fixed, a card made without a hint from its line got the first line of
its word's dictionary page, whatever that line was: Spanish "son" was "tone (pleasant sound)"
before it was "are", French "de" was the name of the letter D, and Chinese 法 was "France"
before it was "law". Cards made then still say so.

Each of those cards is looked at once. What the old reading put first for the card's word is
worked out again, and only a card that still shows exactly that is given the meaning the
look-up gives today. A meaning the learner typed, the wording of the card's translated line,
a meaning from the AI model and a later sense the line chose are none of them that first
line, so they are left alone. So is a first line the card's own translated line agrees with.

Every card looked at is written down (``CardRepair``), changed or not: the dictionary is never
asked about it again, and what a changed card said before is kept.
"""

import asyncio
import html
import logging
import random
import re
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CardRepair, Flashcard
from app.services import meaning_checks
from app.services.dictionary import (
    CHECKED_BY_HAND,
    REQUEST_TIMEOUT_SECONDS,
    WIKTIONARY_LANGUAGE_KEYS,
    WordEntry,
    _wiktionary_page,
    entry_for_kind,
    entry_for_line,
    lookup_entry,
    written_dictionary_form,
)
from app.services.dictionary_forms import BASE_FORM_LANGUAGES
from app.services.word_match import find_literal_match, find_translation_matches

logger = logging.getLogger(__name__)

REPAIR = "dictionary-answer"
# Cards made after this were made with the dictionary read as it is now.
MADE_BEFORE = datetime(2026, 12, 22, 3, 30, tzinfo=UTC)
LANGUAGES = frozenset(WIKTIONARY_LANGUAGE_KEYS)
MAX_CARDS_A_RUN = 5000
# The dictionary is asked slowly: this is a background job and nobody is waiting for it.
SPACING_SECONDS = 0.5
MAX_KEPT_PAGES = 80
# The dictionary not answering (too many requests, an outage) is waited out, and ends the run
# when it goes on. The cards not reached are looked at after the next start.
PAUSE_SECONDS = 20.0
MAX_UNANSWERED_IN_A_ROW = 5
MAX_UNANSWERED_A_RUN = 40
MAX_LISTED = 300

_NOTED_FORM = "Dictionary form: "


@dataclass(frozen=True)
class SavedCard:
    """What the repair reads of a card."""

    id: uuid.UUID
    language: str
    word: str
    meaning: str
    notes: str | None
    line: str
    translation: str


@dataclass(frozen=True)
class Outcome:
    """A card that was looked at. ``new_meaning`` is set where it is to be changed; ``form`` is
    then the dictionary form to name in its notes, and ``keep_form`` one the notes may go on
    naming."""

    card: SavedCard
    new_meaning: str | None = None
    form: str | None = None
    keep_form: str | None = None

    @property
    def changed(self) -> bool:
        return self.new_meaning is not None


# --- What the old reading put first --------------------------------------------------------

_TAG = re.compile(r"<[^>]+>")
_SPACES = re.compile(r"\s+")
_REMARK = re.compile(r"\s*\(([^()]*)\)")
_LATIN_NAME = re.compile(r"[A-Z][a-z]+ [a-z]+(?: (?:var\. |subsp\. )?[a-z]+)?")
_EDGE_PUNCTUATION = " \t\n.,;:!?¡¿\"'“”‘’«»()[]{}…—–-、。！？「」『』・"


def first_definition_then(payload: object, language: str) -> str | None:
    """The line of a dictionary page the old reading put first: the page's first definition
    as plain text, whatever it was (a letter's name, "plural of ..."), found under the
    language's own code. Norwegian, which the dictionary files under "other", was never found."""
    if not isinstance(payload, dict):
        return None
    for key in WIKTIONARY_LANGUAGE_KEYS.get(language, (language,)):
        for entry in payload.get(key) or []:
            for definition in (entry.get("definitions") or []) if isinstance(entry, dict) else []:
                raw = str(definition.get("definition") or "") if isinstance(definition, dict) else ""
                text = _SPACES.sub(" ", html.unescape(_TAG.sub("", raw))).strip()
                if text:
                    return text
    return None


# The Korean particles the old reading took off a word, in its order. Kept here as they were:
# the list the dictionary reads by has grown since.
_PARTICLES_THEN = (
    "에서는", "에게서", "으로는", "이라고", "에서", "에게", "한테", "으로", "이랑", "처럼", "까지", "부터", "보다",
    "마다", "라고", "하고", "은", "는", "이", "가", "을", "를", "의", "에", "도", "로", "와", "과", "만", "랑", "야",
)


def spellings_then(word: str, language: str) -> list[str]:
    """The pages the old reading asked for, in its order. The first one with a definition
    was the answer."""
    spellings = [word] if word == word.lower() else [word, word.lower()]
    if language == "ko":
        stems = [word[: -len(end)] for end in _PARTICLES_THEN if word.endswith(end) and len(word) > len(end)]
        spellings += stems[:3]
    elif language == "de" and word[:1].islower():
        spellings.append(word.capitalize())
    return list(dict.fromkeys(spellings))


def first_sense_then(meaning: str) -> str:
    """A card's meaning as it was cut from the dictionary's line then: up to the first "; ",
    without a long bracket or a Latin name."""
    first = meaning.split("; ", 1)[0].strip() or meaning.strip()

    def dropped(found: re.Match) -> str:
        remark = found.group(1)
        return "" if len(remark.split()) > 3 or _LATIN_NAME.fullmatch(remark) else found.group(0)

    trimmed = re.sub(r"\s*(\.\.\.|…)", "", _REMARK.sub(dropped, first))
    return " ".join(trimmed.split()).strip(" ,;") or first


def _same(text: str) -> str:
    """A meaning as it is compared: capitals, spacing and a closing full stop do not count."""
    return " ".join(text.split()).strip(" .;,:").casefold()


def first_answers(line: str | None) -> set[str]:
    """What a card was given from the dictionary's first line when nothing in the song said
    otherwise: the line cut as it was cut then, and, for the oldest cards, less cut or whole."""
    if not line:
        return set()
    cuts = (first_sense_then(line), line.split("; ", 1)[0], line)
    return {_same(cut) for cut in cuts if _same(cut)}


def own_first(entry: WordEntry | None) -> WordEntry | None:
    """The dictionary's own first entry for a word: the one that stood first before a meaning
    checked by hand was put ahead of it."""
    if entry is None or entry.source != CHECKED_BY_HAND:
        return entry
    return entry.alternatives[0] if entry.alternatives else None


def sung_forms(card: SavedCard, word: str) -> list[str]:
    """The card's word as it stands in its line, where the card is titled with the word's
    dictionary form (낭만 for 낭만을): the card may have been made by looking up either."""
    if card.language not in BASE_FORM_LANGUAGES:
        return []
    in_line = (part.strip(_EDGE_PUNCTUATION) for part in card.line.split())
    return list(dict.fromkeys(part for part in in_line if part != word and part.startswith(word)))[:2]


# --- Asking the dictionary -----------------------------------------------------------------


class _Pages:
    """One connection for a whole run. A page asked for twice is fetched once, and requests
    are spaced out."""

    def __init__(self, client: httpx.AsyncClient, spacing: float) -> None:
        self._client = client
        self._spacing = spacing
        self._next = 0.0
        self._kept: dict[tuple, httpx.Response] = {}
        self.requests = 0

    async def get(self, url: str, *, params: dict | None = None, headers: dict | None = None) -> httpx.Response:
        key = (url, tuple(sorted((params or {}).items())))
        if key in self._kept:
            return self._kept[key]
        wait = self._next - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            response = await self._client.get(url, params=params, headers=headers)
        finally:
            self._next = time.monotonic() + self._spacing
            self.requests += 1
        if response.status_code in (200, 404):  # what a page says, or that there is none
            if len(self._kept) >= MAX_KEPT_PAGES:
                self._kept.clear()
            self._kept[key] = response
        return response


def _unanswered(error: Exception) -> bool:
    """Whether the dictionary gave no answer at all (too many requests, an outage, no
    connection, a page cut short), as against answering that this word cannot be asked for."""
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code == 429 or error.response.status_code >= 500
    return True


def _japanese_base(word: str, line: str) -> str | None:
    from app.services.flashcard_generation import sung_word_base

    return sung_word_base(word, line)


def _japanese_kind(word: str, line: str) -> str | None:
    from app.services.lyric_tokens import japanese_word_kind

    return japanese_word_kind(word, line)


def with_dictionary_form(
    notes: str | None, form: str | None, word: str, language: str, keep: str | None = None
) -> str | None:
    """A card's notes naming this dictionary form, as a card made today would.

    A form the notes already name is replaced where it stands, and the other lines stay. A
    Japanese word that is now its own dictionary form (に the particle, no longer 二, "two")
    loses the line, unless what it names is ``keep``, the form the word has in its line. In
    other languages a form already noted is left when there is none to put in its place.
    """
    lines = (notes or "").splitlines()
    noted = [index for index, line in enumerate(lines) if line.startswith(_NOTED_FORM)]
    if form and form != word:
        named = f"{_NOTED_FORM}{form}"
        if noted:
            lines[noted[0]] = named
        else:
            lines.insert(0, named)
        return "\n".join(lines)
    if noted and language == "ja":
        stays = f"{_NOTED_FORM}{keep}" if keep else None
        kept = [line for index, line in enumerate(lines) if index not in noted or line.strip() == stays]
        return "\n".join(kept) or None
    return notes


def line_says(translation: str, meaning: str) -> bool:
    """Whether the card's translated line uses this meaning: one of its words, or, for a
    meaning made of small words ("by", "too"), the meaning word for word. A first line that
    the line itself uses was most likely confirmed by the line when the card was made."""
    return bool(find_translation_matches(translation, [meaning]) or find_literal_match(translation, [meaning]))


def decide(card: SavedCard, then: set[str], now: tuple[str, str | None] | None, keep_form: str | None = None) -> Outcome:
    """Whether a card is changed, and to what.

    ``then`` is what the old reading put first for the card's word, and ``now`` the meaning
    and dictionary form the look-up gives the card today. A card stays as it is when it does
    not show that first line, when today's answer is the same or no better, and when its own
    translated line uses the meaning it shows and not today's."""
    kept = Outcome(card)
    shown = _same(card.meaning)
    if not shown or shown not in then or now is None:
        return kept  # typed by the learner, chosen by the line, or from the model
    meaning, form = now
    if not _same(meaning) or _same(meaning) == shown:
        return kept
    if meaning_checks.serious(meaning_checks.meaning_problems(meaning)):
        return kept  # never for something worse
    of_use = not meaning_checks.serious(meaning_checks.meaning_problems(card.meaning))
    if of_use and line_says(card.translation, card.meaning) and not find_translation_matches(card.translation, [meaning]):
        return kept  # the card's own line says the sense it shows is the one that was sung
    return Outcome(card, meaning, form, keep_form)


async def _todays_entry(
    pages: _Pages, forms: list[str], language: str, *, jisho_only: bool = False
) -> tuple[WordEntry | None, str | None]:
    """The entry a card for this word is made from today, and the form it was found under."""
    for form in forms:
        entry = await lookup_entry(pages, form, language, jisho_only=jisho_only)
        if entry is not None:
            return entry, form
    return None, None


async def examine(pages: _Pages, card: SavedCard) -> Outcome:
    """Look at one card. Raises when the dictionary cannot be asked."""
    from app.services.flashcard_generation import sense_in_translation

    language = card.language
    word = card.word.strip().strip(_EDGE_PUNCTUATION)
    if not word or not _same(card.meaning):
        return Outcome(card)
    # A Japanese word is looked up by the form it has in the dictionary (置く for 置いて).
    base = _japanese_base(word, card.line) if language == "ja" else None
    kind = _japanese_kind(word, card.line) if language == "ja" else None
    forms = [form for form in (base, word) if form]

    todays = None
    then: set[str] = set()
    if language == "zh":
        from app.services.chinese import senses_then

        then = first_answers(next(iter(senses_then(word)), None))
    elif language == "ja":
        # The cards being repaired were made from Jisho, which is read as it was: what it
        # puts first today is what it put first then. The card as made today comes from the
        # server's own dictionary, further down.
        first = own_first((await _todays_entry(pages, forms, language, jisho_only=True))[0])
        then = first_answers(first.meaning if first else None)
    else:
        for form in (word, *sung_forms(card, word)):
            for spelling in spellings_then(form, language):
                line = first_definition_then(await _wiktionary_page(pages, spelling), language)
                if line:
                    then |= first_answers(line)
                    break
    if _same(card.meaning) not in then:
        return Outcome(card)

    # The card as it would be made today, with its translated line to choose by.
    entry, found_as = todays or await _todays_entry(pages, forms, language)
    chosen = entry_for_line(entry_for_kind(entry, kind), None, card.translation)
    if chosen is None:
        return Outcome(card)
    meaning = sense_in_translation(chosen.glosses, chosen.first_sense, card.translation)
    form = written_dictionary_form(chosen) or (base if base and found_as == base else None)
    return decide(card, then, (meaning, form), keep_form=base)


# --- The run -------------------------------------------------------------------------------


async def unexamined_cards(session: AsyncSession, limit: int = MAX_CARDS_A_RUN) -> list[SavedCard]:
    """Older word cards this repair has not looked at yet, the oldest first."""
    done = select(CardRepair.id).where(CardRepair.flashcard_id == Flashcard.id, CardRepair.repair == REPAIR)
    rows = await session.execute(
        select(
            Flashcard.id,
            Flashcard.language,
            Flashcard.front_word,
            Flashcard.meaning,
            Flashcard.notes,
            Flashcard.example_lyric,
            Flashcard.example_translation,
        )
        .where(
            Flashcard.selection_type == "word",
            Flashcard.language.in_(sorted(LANGUAGES)),
            Flashcard.created_at < MADE_BEFORE,
            ~done.exists(),
        )
        .order_by(Flashcard.created_at, Flashcard.id)
        .limit(limit)
    )
    return [
        SavedCard(id, language, word or "", meaning or "", notes, line or "", translation or "")
        for id, language, word, meaning, notes, line, translation in rows.all()
    ]


async def save_outcome(session: AsyncSession, outcome: Outcome) -> bool:
    """Write down that the card was looked at, and change it if it is to be changed. Returns
    whether it was changed.

    One card, one transaction: no more than that card is ever held while the app is in use. A
    card another run wrote down first is left to that run. A card whose meaning the learner
    changed in the meantime is not touched, and the notes it has now are the ones kept."""
    card = outcome.card
    try:
        current = (
            await session.execute(
                select(Flashcard.meaning, Flashcard.notes).where(Flashcard.id == card.id).with_for_update()
            )
        ).first()
        if current is None:  # deleted while it was being looked at
            await session.rollback()
            return False
        change = outcome.changed and current.meaning == card.meaning
        notes = (
            with_dictionary_form(current.notes, outcome.form, card.word.strip(), card.language, outcome.keep_form)
            if change
            else None
        )
        written = await session.execute(
            insert(CardRepair)
            .values(
                id=uuid.uuid4(),
                flashcard_id=card.id,
                repair=REPAIR,
                changed=change,
                language=card.language,
                word=card.word[:512],
                old_meaning=current.meaning if change else None,
                new_meaning=outcome.new_meaning if change else None,
                old_notes=current.notes if change else None,
                new_notes=notes,
            )
            .on_conflict_do_nothing(index_elements=["flashcard_id", "repair"])
            .returning(CardRepair.id)
        )
        first_to_write = written.scalar_one_or_none() is not None
        if first_to_write and change:
            await session.execute(
                update(Flashcard).where(Flashcard.id == card.id).values(meaning=outcome.new_meaning, notes=notes)
            )
        await session.commit()
        return first_to_write and change
    except IntegrityError:
        await session.rollback()
        return False


def _by_word(cards: list[SavedCard]) -> list[SavedCard]:
    """The cards with the same word together (its pages are then fetched once), and the words
    in no fixed order: a word the dictionary never answers for cannot keep the same cards
    waiting behind it on every start."""
    groups: dict[tuple[str, str], list[SavedCard]] = {}
    for card in cards:
        groups.setdefault((card.language, card.word), []).append(card)
    order = list(groups.values())
    random.shuffle(order)
    return [card for group in order for card in group]


async def repair_dictionary_answers(session: AsyncSession, *, pause: float = PAUSE_SECONDS) -> int:
    """Give older cards that still show what the old reading put first the meaning the
    look-up gives today. Returns how many cards were changed."""
    cards = await unexamined_cards(session)
    await session.commit()  # nothing is held open while the dictionary is asked
    if not cards:
        return 0
    changed = examined = unanswered = in_a_row = 0
    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
        pages = _Pages(client, SPACING_SECONDS)
        for card in _by_word(cards):
            try:
                outcome = await examine(pages, card)
            except (httpx.HTTPError, ValueError) as error:
                if _unanswered(error):
                    unanswered += 1
                    in_a_row += 1
                    logger.warning("Card repair: the dictionary did not answer (%s): %r", card.language, error)
                    if in_a_row >= MAX_UNANSWERED_IN_A_ROW or unanswered >= MAX_UNANSWERED_A_RUN:
                        break
                    await asyncio.sleep(pause)
                    continue  # not written down: looked at again after the next start
                outcome = Outcome(card)  # this word cannot be asked for: nothing to go by
            in_a_row = 0
            examined += 1
            changed += await save_outcome(session, outcome)
    logger.info(
        "Card repair: looked at %d of %d older cards and changed %d; %d wait for the next start (%d requests)",
        examined,
        len(cards),
        changed,
        len(cards) - examined,
        pages.requests,
    )
    return changed


# --- For the owner's page ------------------------------------------------------------------


@dataclass(frozen=True)
class RepairedMeaning:
    language: str
    word: str
    old_meaning: str
    new_meaning: str
    cards: int


async def repair_counts(session: AsyncSession) -> tuple[int, int]:
    """How many cards the repair has looked at, and how many of them it changed."""
    row = (
        await session.execute(
            select(func.count(), func.count().filter(CardRepair.changed.is_(True))).where(CardRepair.repair == REPAIR)
        )
    ).one()
    return int(row[0] or 0), int(row[1] or 0)


async def repaired_meanings(session: AsyncSession) -> list[RepairedMeaning]:
    """What the repair changed: each word with the meaning it had and the one it was given,
    the changes made on the most cards first."""
    cards = func.count()
    rows = await session.execute(
        select(CardRepair.language, CardRepair.word, CardRepair.old_meaning, CardRepair.new_meaning, cards)
        .where(CardRepair.repair == REPAIR, CardRepair.changed.is_(True))
        .group_by(CardRepair.language, CardRepair.word, CardRepair.old_meaning, CardRepair.new_meaning)
        .order_by(cards.desc(), CardRepair.language, CardRepair.word)
        .limit(MAX_LISTED)
    )
    return [
        RepairedMeaning(language, word, old or "", new or "", count) for language, word, old, new, count in rows.all()
    ]


def repaired_as_text(repaired: list[RepairedMeaning]) -> str:
    """The changes as plain text, to copy out of the page."""
    cards = sum(item.cards for item in repaired)
    lines = [f"Card repair: {cards} card{'' if cards == 1 else 's'} given a new meaning ({len(repaired)} different changes)"]
    for item in repaired:
        cards = f"{item.cards} card{'' if item.cards == 1 else 's'}"
        lines.append(f'[{item.language}] {item.word}: "{item.old_meaning}" -> "{item.new_meaning}" ({cards})')
    return "\n".join(lines)


async def repair_card_readings(session: AsyncSession) -> int:
    """Japanese word cards whose reading is the dictionary form's get the reading of the word
    on the card: 忘れて read わすれて, where わすれる was saved. Returns how many were changed."""
    from app.services.readings import reading_fits, reading_for_card

    cards = await session.scalars(
        select(Flashcard).where(
            Flashcard.language == "ja", Flashcard.selection_type == "word", Flashcard.reading.is_not(None)
        )
    )
    changed = 0
    for card in cards:
        if reading_fits(card.front_word, card.reading):
            continue
        right = reading_for_card(card.front_word, card.reading, "ja")
        if right and right != card.reading:
            card.reading = right
            changed += 1
    if changed:
        await session.commit()
        logger.info("Readings: %d Japanese cards now read as the word on the card", changed)
    return changed
