"""Chinese lyrics: real words to tap, pinyin, and meanings, all worked out locally.

Chinese is written without spaces, so a line is split into words here (jieba), each word gets
its pinyin (pypinyin) and its meaning comes from the CC-CEDICT dictionary that ships with
pycccedict. Everything loads on first use, so a server that never sees a Chinese song pays
nothing for it.

CC-CEDICT is licensed CC BY-SA 4.0 (https://www.mdbg.net/chinese/dictionary?page=cc-cedict).
"""

from __future__ import annotations

import gzip
import os
import re
import sys
from functools import lru_cache
from pathlib import Path

from app.services.dictionary import MAX_GLOSSES, MAX_MEANINGS, WordEntry
from app.services.lyric_tokens import LyricToken

_HAN = re.compile("[㐀-䶿一-鿿豈-﫿]")
# One dictionary line: "月亮 月亮 [yue4 liang5] /the moon/"
_ENTRY = re.compile(r"^(\S+) (\S+) \[([^\]]*)\] /(.*)/\s*$")
_CLASSIFIER_NOTE = re.compile(r"^CL:")
_PINYIN_NOTE = re.compile(r"\[[a-zA-Z0-9:,· ]+\]")
_VARIANT_PAIR = re.compile(r"([㐀-鿿]+)\|[㐀-鿿]+")
# Senses that point at another entry tell a learner nothing on their own.
_POINTERS = ("variant of", "old variant of", "erhua variant of", "see ", "see also ", "surname ", "used in ")
_CONTENT_KINDS = {"noun", "verb", "adjective", "adverb", "pronoun", "phrase"}
# Labels that say what kind of word it is, not what it means: "(bound form) up" is "up" on a
# card. Labels that tell senses apart ("(literary)", "(coll.)", "(math.)") stay.
_GRAMMAR_LABEL = re.compile(
    r"^\((?:adverb|adjective|noun|verb|pronoun|conjunction|preposition|interjection|classifier|specifier|"
    r"prefix|suffix|bound form|attributive|transitive|intransitive|onom\.)\)\s*(?=\S)"
)
_OLD_SENSE = re.compile(r"^\((?:old|archaic|arch\.)\)")


def has_han(text: str) -> bool:
    return bool(_HAN.search(text))


def _pinyin():
    # The phrase tables cost far more memory than they are worth here: whole words take their
    # reading from the dictionary, and only single characters are read by pypinyin.
    os.environ.setdefault("PYPINYIN_NO_PHRASES", "true")
    os.environ.setdefault("PYPINYIN_NO_DICT_COPY", "true")
    import pypinyin

    return pypinyin


def _numbered_pinyin(text: str) -> str:
    """The usual reading of each character, as the dictionary writes it ("de5", "ai4")."""
    pypinyin = _pinyin()
    parts = pypinyin.lazy_pinyin(text, style=pypinyin.Style.TONE3, neutral_tone_with_five=True, errors="ignore")
    return " ".join(parts).lower()


def _marked(numbered: str) -> str:
    """Dictionary pinyin with tone marks ("yue4 liang5" -> "yuè liang")."""
    _pinyin()
    from pypinyin.contrib.tone_convert import to_tone

    return " ".join(to_tone(part.replace("u:", "v")) for part in numbered.split() if part[:1].isalpha())


def chinese_reading(text: str) -> str | None:
    """Pinyin with tone marks ("月亮" -> "yuè liang"); None when there is nothing to read out."""
    if not has_han(text):
        return None
    entries = _cedict().get(text)
    usual = _numbered_pinyin(text)
    if entries:
        # A word the dictionary knows is read as the dictionary says, which gets tone changes
        # inside words right. With several readings, the usual one wins.
        readings = [pinyin for pinyin, _ in entries]
        return _marked(usual if usual in readings else readings[0]) or None
    return _marked(usual) or None


@lru_cache(maxsize=1)
def _cedict() -> dict[str, tuple[tuple[str, tuple[str, ...]], ...]]:
    """Every spelling (simplified and traditional) -> its entries as (numbered pinyin, senses)."""
    from pycccedict import cccedict

    path = Path(cccedict.__file__).parent / "data" / "cedict_1_0_ts_utf-8_mdbg.txt.gz"
    index: dict[str, list[tuple[str, tuple[str, ...]]]] = {}
    with gzip.open(path, mode="rt", encoding="utf-8") as handle:
        for line in handle:
            found = _ENTRY.match(line)
            if not found:
                continue
            traditional, simplified, pinyin, body = found.groups()
            senses = tuple(part.strip() for sense in body.split("/") for part in sense.split(";") if part.strip())
            if not senses:
                continue
            item = (sys.intern(pinyin.lower()), senses)
            for spelling in {simplified, traditional}:
                index.setdefault(spelling, []).append(item)
    return {spelling: tuple(items) for spelling, items in index.items()}


# "world (CL:個)": the measure word a noun takes, noted inside a sense.
_CLASSIFIER_ASIDE = re.compile(r"\s*\(CL:[^()]*\)")


def _tidy(sense: str) -> str:
    """A dictionary sense without its cross-reference clutter ("個|个[ge4]" -> "個") and
    without a label for its kind of word ("(adverb) also" -> "also")."""
    sense = _CLASSIFIER_ASIDE.sub("", _VARIANT_PAIR.sub(r"\1", _PINYIN_NOTE.sub("", sense)))
    return _GRAMMAR_LABEL.sub("", sense.strip())


def _usable(senses: tuple[str, ...]) -> list[str]:
    kept = [sense for sense in senses if not _CLASSIFIER_NOTE.match(sense)]
    plain = [sense for sense in kept if not sense.lower().startswith(_POINTERS)]
    tidied = [tidy for sense in (plain or kept) if (tidy := _tidy(sense))]
    # A sense no longer in use waits behind the ones that are.
    return [s for s in tidied if not _OLD_SENSE.match(s)] + [s for s in tidied if _OLD_SENSE.match(s)]


def senses_then(word: str) -> list[str]:
    """A word's senses in the order they were given before a word was put ahead of a name, an
    abbreviation or a sound written the same, and worded as they were before labels and
    measure words were taken off: 法 was first "France" and then "law", 以 "abbr. for Israel",
    上 "(bound form) up". Cards made then still say so; the repair of older cards finds them
    by this."""
    entries = _cedict().get(word)
    if not entries:
        return []
    wanted = _numbered_pinyin(word)

    def tidy(sense: str) -> str:
        return _VARIANT_PAIR.sub(r"\1", _PINYIN_NOTE.sub("", sense)).strip()

    def usable(raw: tuple[str, ...]) -> list[str]:
        kept = [sense for sense in raw if not _CLASSIFIER_NOTE.match(sense)]
        plain = [sense for sense in kept if not sense.lower().startswith(_POINTERS)]
        return [tidy(sense) for sense in (plain or kept) if tidy(sense)]

    ranked = sorted(
        entries,
        key=lambda item: (item[0] != wanted, not usable(item[1]) or item[1][0].lower().startswith(_POINTERS)),
    )
    senses: list[str] = []
    for pinyin, raw in ranked:
        if pinyin != ranked[0][0]:
            continue
        for sense in usable(raw):
            if sense not in senses:
                senses.append(sense)
    return senses


@lru_cache(maxsize=4096)
def lookup_chinese(word: str) -> WordEntry | None:
    """The CC-CEDICT entry for a word, choosing the reading it has when it stands alone."""
    entries = _cedict().get(word)
    if not entries:
        return None
    wanted = _numbered_pinyin(word)
    # "的" is "de" far more often than "dì" (bull's-eye): take the entry that is read the usual way,
    # then the one that says the most, not whichever the dictionary lists first.
    # Read the same way, a word comes before a name, an abbreviation or a sound: 日 is first
    # "abbr. for Japan" and then "sun, day"; 中 is "China" and then "within, middle"; 当 is the
    # sound of a bell ("dong") and then "to be".
    def first_of(item) -> str:
        usable = _usable(item[1])
        return usable[0] if usable else ""

    def points(item) -> bool:
        return not _usable(item[1]) or item[1][0].lower().startswith(_POINTERS)

    def is_aside(item) -> bool:
        first = first_of(item)
        named = first.removeprefix("the ")
        return (
            item[1][0].startswith("(onom.")
            or "abbr. for" in first
            or (named[:1].isupper() and not named.startswith(("I/", "I ")) and named != "I")
        )

    has_word = any(item[0] == wanted and not points(item) and not is_aside(item) for item in entries)
    ranked = sorted(entries, key=lambda item: (item[0] != wanted, points(item), has_word and is_aside(item)))
    senses: list[str] = []
    for pinyin, raw in ranked:
        if pinyin != ranked[0][0]:
            continue  # another reading is another word
        for sense in _usable(raw):
            if sense not in senses:
                senses.append(sense)
    if not senses:
        return None
    return WordEntry(
        meaning="; ".join(senses[:MAX_MEANINGS]),
        reading=chinese_reading(word),
        dictionary_form=word,
        source="CC-CEDICT",
        glosses=tuple(senses[:MAX_GLOSSES]),
    )


@lru_cache(maxsize=1)
def _segmenter():
    import jieba

    jieba.setLogLevel(60)
    jieba.initialize()
    return jieba


@lru_cache(maxsize=1)
def _word_tags() -> dict[str, str]:
    """jieba's part-of-speech tag for the words of its dictionary that are not plain nouns.

    Nouns are two thirds of the list, so they are left out and found by ``_tag`` instead.
    """
    tags: dict[str, str] = {}
    with _segmenter().get_dict_file() as handle:
        for raw in handle:
            parts = raw.decode("utf-8").split()
            if len(parts) == 3 and (not parts[2].startswith("n") or parts[2] == "vn"):
                tags[parts[0]] = sys.intern(parts[2])
    return tags


def _tag(word: str) -> str:
    known = _word_tags().get(word)
    if known:
        return known
    return "n" if _segmenter().dt.FREQ.get(word) else ""


def _kind(tag: str, word: str) -> str:
    """The word class shown to learners, from jieba's tag."""
    if not has_han(word):
        return "other"
    if tag in ("i", "l"):
        return "phrase"
    if tag == "zg":
        return "adverb"  # 很, 却: small words that colour what follows
    if tag.startswith("vn") or tag[:1] in ("n", "s", "t", "f"):
        # The word list calls many verbs nouns (学会, 问). The dictionary says "to ..." for a verb.
        entry = lookup_chinese(word)
        return "verb" if entry is not None and entry.first_sense.startswith("to ") else "noun"
    if tag.startswith("v"):
        return "verb"
    if tag[:1] in ("a", "z", "b"):
        return "adjective"
    if tag.startswith("d"):
        return "adverb"
    if tag.startswith("r"):
        return "pronoun"
    if tag[:1] in ("u", "y", "p"):
        return "particle"
    if tag.startswith("c"):
        return "conjunction"
    if tag[:1] in ("e", "o"):
        return "interjection"
    if not tag and _cedict().get(word):
        first = _usable(_cedict()[word][0][1])
        return "verb" if first and first[0].startswith("to ") else "noun"
    return "other"


def _dictionary_pieces(word: str) -> list[str] | None:
    """A long run split into dictionary words, longest first; None if a piece is not a word."""
    dictionary = _cedict()
    pieces: list[str] = []
    start = 0
    while start < len(word):
        for end in range(len(word), start, -1):
            if end - start == 1 or word[start:end] in dictionary:
                break
        piece = word[start:end]
        if piece not in dictionary:
            return None
        pieces.append(piece)
        start = end
    return pieces if len(pieces) > 1 else None


# Small words of grammar that stand before a word (不, 很, 一, 这 ...) or after one (着, 了, 上, 里 ...).
_OPENERS = frozenset("不没别很最更太真好也都就才再又还已曾将正一二三四五六七八九十两几这那每各某本此该")
_CLOSERS = frozenset("着了过在到于上下里中内外前后们的地得吗呢吧啊呀")


def _splits(word: str) -> bool:
    """Whether a run the dictionary does not know may be taken apart into words it knows.

    A four-character saying is one thing. Two characters are taken apart only where one of
    them is a small word of grammar: 一个 is 一 and 个, 很多 is 很 and 多, 看着 is 看 and 着,
    脸上 is 脸 and 上. Any other pair the dictionary lacks is more likely a name or a new
    word, which its characters do not explain.
    """
    tag = _tag(word)
    if tag == "i":
        return False
    if len(word) >= 3:
        return True
    return bool(tag) and not tag.startswith("n") and (word[0] in _OPENERS or word[-1] in _CLOSERS)


def to_simplified(line: str) -> str:
    """The line in simplified characters, which the word splitter knows best. Same length."""
    from zhconv import convert

    converted = convert(line, "zh-hans")
    return converted if len(converted) == len(line) else line


# A word with this many glosses, or more than one reading, is no longer a plain look-up.
# CC-CEDICT lists near-synonyms as separate glosses ("we", "us", "our"), so the bar is high.
MANY_GLOSSES = 7


def chinese_word_ease(word: str) -> str | None:
    """How easy the word is to look up: "clear", "several" or "unknown". None if not Chinese."""
    if not has_han(word):
        return None
    entries = _cedict().get(to_simplified(word))
    if not entries:
        return "unknown"
    # Entries that only point elsewhere ("surname Lu", "variant of ...") are not meanings.
    real = [
        (pinyin, senses)
        for pinyin, senses in entries
        if any(not sense.lower().startswith(_POINTERS) for sense in senses if not _CLASSIFIER_NOTE.match(sense))
    ]
    if not real:
        return "clear"
    readings = {pinyin for pinyin, _ in real}
    glosses = sum(len(_usable(senses)) for _, senses in real)
    return "several" if len(readings) > 1 or glosses >= MANY_GLOSSES else "clear"


def tokenize_chinese_line(line: str) -> list[LyricToken]:
    """Words of one line; joining their ``text`` gives the line back exactly."""
    simplified = to_simplified(line)
    dictionary = _cedict()

    words: list[str] = []
    for word in _segmenter().cut(simplified, HMM=False):
        # The splitter's word list holds some long runs that are not words ("月亮代表"). When the
        # dictionary does not know the run but knows its parts, the parts are the words.
        pieces = None
        if len(word) >= 2 and has_han(word) and word not in dictionary and _splits(word):
            pieces = _dictionary_pieces(word)
        words.extend(pieces or [word])

    tokens: list[LyricToken] = []
    position = 0
    for word in words:
        text = line[position : position + len(word)]
        position += len(word)
        if not text:
            continue
        is_word = any(char.isalnum() for char in text)
        kind = _kind(_tag(word), word) if is_word else None
        tokens.append(
            LyricToken(
                text=text,
                base=text,
                reading=chinese_reading(text) if is_word else None,
                tappable=is_word,
                content=is_word and kind in _CONTENT_KINDS,
                kind=("other" if kind == "phrase" else kind) if is_word else None,
                ease=chinese_word_ease(word) if is_word else None,
            )
        )
    return tokens
