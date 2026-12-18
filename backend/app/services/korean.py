"""Dictionary forms of Korean words as they are sung.

Korean writes particles onto the end of a word (낭만 + 을). A card is titled with the word
itself, so the particle is taken off when the dictionary knows the word without it.
"""

import logging

from app.services.dictionary import KOREAN_PARTICLES
from app.services.word_types import _fetch_all, parse_word_class

logger = logging.getLogger(__name__)

# Only words that take particles: a verb form that happens to end like one is left alone.
_TAKES_PARTICLES = frozenset({"noun", "pronoun", "proper noun", "numeral"})
# "하고" also ends verbs (사랑하고), where it is no particle.
_AMBIGUOUS_ENDINGS = frozenset({"하고"})
MAX_CACHE_ENTRIES = 5000

_cache: dict[str, str] = {}


def _stems(word: str) -> list[str]:
    return [
        word[: -len(ending)]
        for ending in KOREAN_PARTICLES
        if ending not in _AMBIGUOUS_ENDINGS and word.endswith(ending) and len(word) > len(ending)
    ]


def choose_base(word: str, pages: dict[str, str]) -> str:
    """The word without its particle, going by the dictionary pages found for it."""
    own = pages.get(word)
    if own and parse_word_class(own, "ko"):
        return word  # a word in its own right (나이, 고양이)
    for stem in _stems(word):
        page = pages.get(stem)
        if page and parse_word_class(page, "ko") in _TAKES_PARTICLES:
            return stem
    return word


async def korean_base_forms(words: list[str]) -> dict[str, str]:
    """Each word's dictionary form. A word is given back unchanged when it has no particle,
    is not in the dictionary without it, or the dictionary could not be asked."""
    result = {word: _cache[word] for word in words if word in _cache}
    todo = [word for word in dict.fromkeys(words) if word not in result and _stems(word)]
    for word in words:
        result.setdefault(word, word)
    if not todo:
        return result

    titles = list(dict.fromkeys(title for word in todo for title in [word, *_stems(word)]))
    try:
        pages, asked = await _fetch_all(titles)
    except Exception:  # the card is still made, titled as sung
        logger.warning("Korean dictionary forms could not be looked up", exc_info=True)
        return result
    if len(_cache) >= MAX_CACHE_ENTRIES:
        _cache.clear()
    for word in todo:
        if not all(title in asked for title in [word, *_stems(word)]):
            continue  # not answered: ask again another time
        result[word] = _cache[word] = choose_base(word, pages)
    return result


async def korean_base_form(word: str) -> str:
    return (await korean_base_forms([word]))[word]
