"""Dictionary forms of words as they are sung, for languages that put endings on a noun.

Korean writes particles onto the end of a word (낭만 + 을), Nepali its postpositions
(घर + मा), and Turkish and Finnish their case endings (ev + de, talo + ssa). A card is
titled with the word itself, so the ending comes off when the dictionary says what the word
is without it. Only nouns and pronouns are changed: a verb stays as it is sung, and the
card names its dictionary form in a note.
"""

import logging
import re

from app.services.korean import (
    KOREAN_PARTICLES,
    NounReading,
    korean_particle_fits,
    likely_first,
    noun_readings,
    verb_readings,
)
from app.services.word_types import LANGUAGE_SECTIONS, _fetch_all, parse_word_class

logger = logging.getLogger(__name__)

BASE_FORM_LANGUAGES = frozenset({"ko", "ne", "tr", "fi"})

# Only words that take such endings: a verb form that happens to end like one is left alone.
_TAKES_ENDINGS = frozenset({"noun", "pronoun", "proper noun", "numeral"})
_VERBS = frozenset({"verb", "adjective"})

# Endings tried when the dictionary has no page for the word as sung, longest first.
_NEPALI_ENDINGS = (
    "हरूलाई", "हरूको", "हरूमा", "हरूले", "देखि", "सम्म", "लाई", "बाट", "सँग", "सित", "तिर", "हरू",
    "भित्र", "माथि", "को", "का", "की", "मा", "ले",
)
_TURKISH_ENDINGS = (
    "lerinde", "larında", "lerinden", "larından", "lerine", "larına", "imde", "ımda", "umda", "ümde",
    "inde", "ında", "unda", "ünde", "inden", "ından", "undan", "ünden", "lerde", "larda", "lerden",
    "lardan", "lere", "lara", "leri", "ları", "nden", "ndan", "den", "dan", "ten", "tan", "nde", "nda",
    "de", "da", "te", "ta", "yle", "yla", "le", "la", "nin", "nın", "nun", "nün", "in", "ın", "un", "ün",
    "ye", "ya", "yi", "yı", "yu", "yü", "e", "a", "i", "ı", "u", "ü",
)
_FINNISH_ENDINGS = (
    "nsa", "nsä", "mme", "nne", "kaan", "kään", "kin", "han", "hän", "ni", "si", "ko", "kö", "pa", "pä",
)
_ENDINGS = {
    # "하고" also ends verbs (사랑하고), where it is no particle.
    "ko": tuple(ending for ending in KOREAN_PARTICLES if ending != "하고"),
    "ne": _NEPALI_ENDINGS,
    "tr": _TURKISH_ENDINGS,
    "fi": _FINNISH_ENDINGS,
}
# A Turkish or Finnish stem shorter than this is too likely to be another word.
_SHORTEST_STEM = {"tr": 2, "fi": 3}
MAX_STEMS = 4
MAX_CACHE_ENTRIES = 5000

_cache: dict[tuple[str, str], str] = {}

_DEFINITION_LINE = re.compile(r"^#(?![#:*])\s*(.*)$", re.MULTILINE)
_LABEL = re.compile(r"^\{\{(?:lb|label|lbl)\|[^{}]*\}\}\s*")
_FORM_OF = r"^\{{\{{(?:infl of|inflection of|plural of|genitive of|accusative of|dative of)\|{language}\|([^|{{}}<]+)[^{{}}]*\}}\}}\s*\.?\s*$"


def _stems(word: str, language: str) -> list[str]:
    shortest = _SHORTEST_STEM.get(language, 1)
    stems = [
        word[: -len(ending)]
        for ending in _ENDINGS.get(language, ())
        if word.endswith(ending)
        and len(word) - len(ending) >= shortest
        and (language != "ko" or korean_particle_fits(word[: -len(ending)], ending))
    ]
    return list(dict.fromkeys(stems))[:MAX_STEMS]


def _section(wikitext: str, language: str) -> str | None:
    for section in LANGUAGE_SECTIONS.get(language, ()):
        found = re.search(
            rf"^=={re.escape(section)}==\s*$(.*?)(?=^==[^=]|\Z)", wikitext, re.MULTILINE | re.DOTALL
        )
        if found:
            return found.group(1)
    return None


def page_word(title: str, wikitext: str | None, language: str) -> tuple[str, str] | None:
    """What a dictionary page says its word is: (dictionary form, class).

    The dictionary form is the title itself when the page gives the word a meaning of its
    own, and the word it points at when every meaning is "a form of" that one word. None
    when the page has nothing for the language.
    """
    if not wikitext:
        return None
    kind = parse_word_class(wikitext, language)
    body = _section(wikitext, language)
    if not kind or body is None:
        return None
    form_of = re.compile(_FORM_OF.format(language=re.escape(language)))
    lemmas: set[str] = set()
    for line in _DEFINITION_LINE.findall(body):
        text = line.strip()
        while _LABEL.match(text):
            text = _LABEL.sub("", text, count=1)
        pointed = form_of.match(text)
        if not pointed:
            return title, kind  # a meaning of its own
        lemmas.add(pointed.group(1).strip())
    if len(lemmas) == 1:
        return lemmas.pop(), kind
    return title, kind


def _korean_nouns(word: str) -> list[NounReading]:
    """The word read as a noun with a particle. "하고" also ends verbs (사랑하고), where it is
    no particle, so it is not taken off."""
    return [reading for reading in noun_readings(word) if reading.particle != "하고"]


def _korean_base(word: str, pages: dict[str, str]) -> str:
    """A Korean word without its particle, unless the dictionary has a verb the word is
    likelier a form of: 우는 is 울다 (to cry) with 는, and not 우 with the particle 는."""
    nouns: dict[NounReading, str] = {}
    for reading in _korean_nouns(word):
        found = page_word(reading.stem, pages.get(reading.stem), "ko")
        if found is not None and found[1] in _TAKES_ENDINGS:
            nouns[reading] = found[0]
    verbs = [
        reading
        for reading in verb_readings(word)
        if (found := page_word(reading.lemma, pages.get(reading.lemma), "ko")) is not None and found[1] in _VERBS
    ]
    likeliest = next(iter(likely_first(list(nouns), verbs)), None)
    return nouns[likeliest] if isinstance(likeliest, NounReading) else word


def _titles(word: str, language: str) -> list[str]:
    """The pages that say what a word is: its own and the word without its ending, and for
    Korean the verbs it could be a form of instead."""
    if language != "ko":
        return [word, *_stems(word, language)]
    stems = [reading.stem for reading in _korean_nouns(word)]
    # Only a word that could lose a particle is checked against verbs, and against the few
    # that cover most of it: a verb that covers less never comes before the noun.
    verbs = [reading.lemma for reading in verb_readings(word)[:MAX_STEMS]] if stems else []
    return list(dict.fromkeys([word, *stems, *verbs]))


def choose_base(word: str, pages: dict[str, str], language: str = "ko") -> str:
    """The word without its ending, going by the dictionary pages found for it."""
    own = page_word(word, pages.get(word), language)
    if own is not None:
        base, kind = own
        return base if kind in _TAKES_ENDINGS else word
    if language == "ko":
        return _korean_base(word, pages)
    for stem in _stems(word, language):
        found = page_word(stem, pages.get(stem), language)
        if found is not None and found[1] in _TAKES_ENDINGS:
            return found[0]
    return word


async def base_forms(words: list[str], language: str) -> dict[str, str]:
    """Each word's dictionary form. A word is given back unchanged when its language has no
    such endings, the dictionary does not know it, or the dictionary could not be asked."""
    result = {word: _cache.get((language, word), word) for word in words}
    if language not in BASE_FORM_LANGUAGES:
        return result
    todo = [word for word in dict.fromkeys(words) if (language, word) not in _cache]
    if not todo:
        return result

    # The dictionary files a word in small letters; a line's first word is sung with a capital.
    looked_up = {word: (word.lower() if language in _SHORTEST_STEM else word) for word in todo}
    titles_of = {word: _titles(looked_up[word], language) for word in todo}
    titles = list(dict.fromkeys(title for titles in titles_of.values() for title in titles))
    try:
        pages, asked = await _fetch_all(titles)
    except Exception:  # the card is still made, titled as sung
        logger.warning("Dictionary forms could not be looked up (%s)", language, exc_info=True)
        return result
    if len(_cache) >= MAX_CACHE_ENTRIES:
        _cache.clear()
    for word in todo:
        if not all(title in asked for title in titles_of[word]):
            continue  # not answered: ask again another time
        base = choose_base(looked_up[word], pages, language)
        result[word] = _cache[(language, word)] = word if base == looked_up[word] else base
    return result


async def base_form(word: str, language: str) -> str:
    return (await base_forms([word], language))[word]
