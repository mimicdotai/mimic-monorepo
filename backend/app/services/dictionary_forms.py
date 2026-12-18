"""Dictionary forms of words as they are sung, for languages that put endings on a noun.

Korean writes particles onto the end of a word (낭만 + 을), Nepali its postpositions
(घर + मा), and Turkish and Finnish their case endings (ev + de, talo + ssa). A card is
titled with the word itself, so the ending comes off when the dictionary says what the word
is without it. Only nouns and pronouns are changed: a verb stays as it is sung.
"""

import logging
import re

from app.services.dictionary import KOREAN_PARTICLES
from app.services.word_types import LANGUAGE_SECTIONS, _fetch_all, parse_word_class

logger = logging.getLogger(__name__)

BASE_FORM_LANGUAGES = frozenset({"ko", "ne", "tr", "fi"})

# Only words that take such endings: a verb form that happens to end like one is left alone.
_TAKES_ENDINGS = frozenset({"noun", "pronoun", "proper noun", "numeral"})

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
# Korean particles that only follow a word ending in a consonant, or only one ending in a vowel.
# "말라고" is therefore no "말" + "라고": after the ㄹ of 말 the particle would be "이라고".
_AFTER_CONSONANT = frozenset({"은", "이", "을", "과", "이랑", "이라고", "으로", "으로는"})
_AFTER_VOWEL = frozenset({"는", "가", "를", "와", "랑", "라고", "야"})
_RIEUL = 8

# A Turkish or Finnish stem shorter than this is too likely to be another word.
_SHORTEST_STEM = {"tr": 2, "fi": 3}
MAX_STEMS = 4
MAX_CACHE_ENTRIES = 5000

_cache: dict[tuple[str, str], str] = {}

_DEFINITION_LINE = re.compile(r"^#(?![#:*])\s*(.*)$", re.MULTILINE)
_LABEL = re.compile(r"^\{\{(?:lb|label|lbl)\|[^{}]*\}\}\s*")
_FORM_OF = r"^\{{\{{(?:infl of|inflection of|plural of|genitive of|accusative of|dative of)\|{language}\|([^|{{}}<]+)[^{{}}]*\}}\}}\s*\.?\s*$"


def korean_particle_fits(stem: str, particle: str) -> bool:
    """Whether the particle can follow the word, going by the sound the word ends in."""
    last = ord(stem[-1]) - 0xAC00 if stem else -1
    if not 0 <= last < 11172:
        return True  # not a Korean syllable: nothing to go by
    final = last % 28
    if particle in _AFTER_CONSONANT:
        # "으로" is "로" after ㄹ (길로), so it does not follow ㄹ either.
        return final != 0 and not (particle.startswith("으로") and final == _RIEUL)
    if particle in _AFTER_VOWEL:
        return final == 0
    if particle == "로":
        return final in (0, _RIEUL)
    return True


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


def choose_base(word: str, pages: dict[str, str], language: str = "ko") -> str:
    """The word without its ending, going by the dictionary pages found for it."""
    own = page_word(word, pages.get(word), language)
    if own is not None:
        base, kind = own
        return base if kind in _TAKES_ENDINGS else word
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
    titles_of = {word: [looked_up[word], *_stems(looked_up[word], language)] for word in todo}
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
