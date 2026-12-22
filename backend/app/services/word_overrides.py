"""Meanings checked by hand for very common words.

A dictionary lists a word's meanings in the order its editors wrote them, which is often the
order of the word's history and not of its use: Norwegian "å" is first "a stream" and only
then the "to" before every verb, Chinese 被 is a quilt before it is the "by" of the passive,
French "est" is the east before it is "is". These are the words a learner taps most, so the
meaning that is nearly always sung is written down and comes first. The dictionary's own
entry stays beside it, and the line a word is sung in can still choose it ("a sheep in the
field").

The meanings are kept one language to a file in ``app/data/checked_meanings/<code>.tsv``:

    word <TAB> meaning <TAB> dictionary form

Senses are separated with "; " and the first one is what a card shows. The dictionary form is
given only for a word that is a form of another ("går" is sung far more often as a form of
"gå" than as the "går" of "i går", yesterday), and the meaning is then that word's. Lines
that start with "#" are notes. Words are written in small letters; a German noun may be
listed with its capital as well ("Weg": the way, beside "weg": away), and is then what the
word means where it is written that way.

Every line is there because the sweep of the most common words (scripts/dictionary_sweep.py)
showed the dictionary leading with something else, or because someone pressed "This is
wrong" on a card. A reported word is fixed the same way: add a line.
"""

from functools import lru_cache
from pathlib import Path

CHECKED_MEANINGS = Path(__file__).resolve().parent.parent / "data" / "checked_meanings"


@lru_cache(maxsize=None)
def checked_meanings(language: str) -> dict[str, tuple[str, str | None]]:
    """A language's checked meanings: word -> (meaning, dictionary form or None)."""
    path = CHECKED_MEANINGS / f"{language}.tsv"
    if not language.isalpha() or not path.is_file():
        return {}
    found: dict[str, tuple[str, str | None]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        word, meaning, base = (line.split("\t") + ["", ""])[:3]
        if word.strip() and meaning.strip():
            found[word.strip()] = (meaning.strip(), base.strip() or None)
    return found


def checked_languages() -> list[str]:
    """The languages that have a file of checked meanings."""
    return sorted(path.stem for path in CHECKED_MEANINGS.glob("*.tsv"))


def in_small_letters(word: str, language: str) -> str:
    """The word in small letters, the way its language writes them.

    Turkish has two letters where English has one: İ with i, and I with ı. "İçin" is "için"
    and "Işık" is "ışık", which is how the dictionary files them."""
    if language == "tr":
        word = word.replace("İ", "i").replace("I", "ı")
    return word.lower()


def with_a_capital(word: str, language: str) -> str:
    """The word with a capital, as a name is written: Turkish "istanbul" is "İstanbul"."""
    if language == "tr" and word[:1] in ("i", "ı"):
        return ("İ" if word[0] == "i" else "I") + word[1:]
    return word.capitalize()


def fixed_meaning(word: str, language: str) -> tuple[str, str | None] | None:
    """(meaning, dictionary form or None) checked by hand for this word, if it has one."""
    word = word.strip().replace("’", "'").replace("ʼ", "'")  # quelqu’un as quelqu'un
    known = checked_meanings(language)
    if language == "de" and word[:1].isupper() and not word.isupper() and word in known:
        # German writes a noun with a capital: "Weg" is the way, and "weg" is away.
        return known[word]
    word = in_small_letters(word, language)
    if language == "zh":
        from app.services.chinese import to_simplified  # 這樣 is listed as 这样

        word = to_simplified(word)
    return known.get(word)
