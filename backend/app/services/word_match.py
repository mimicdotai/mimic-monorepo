"""Find which words of an English translation correspond to a selected lyric word.

There is no word alignment here, only a dictionary: the selected word's English meanings are
compared with the words of the line's translation. When none of them appears, nothing is
highlighted rather than guessing.
"""

import re

_WORD = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)?")
_BRACKETED = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_SUFFIXES = ("ingly", "edly", "ing", "ies", "ied", "ed", "es", "ly", "s")
_STOPWORDS = frozenset(
    "a an the to of in on at by for with from as and or but if so not no be is am are was were been being it its "
    "this that these those do does did have has had will would can could may might shall should must one's "
    "oneself someone something sth sb etc esp e g i you he she we they me him her us them my your his our their "
    "up out off into over about than then there here very just also too".split()
)


def _stem(word: str) -> str:
    stem = word.lower().replace("’", "'").split("'")[0]
    for suffix in _SUFFIXES:
        if stem.endswith(suffix) and len(stem) - len(suffix) >= 3:
            stem = stem[: -len(suffix)]
            if suffix == "ies" or suffix == "ied":
                stem += "y"
            break
    if len(stem) > 3 and stem.endswith("e"):
        stem = stem[:-1]
    # running -> runn -> run
    if len(stem) > 3 and stem[-1] == stem[-2] and stem[-1] not in "aeiouls":
        stem = stem[:-1]
    return stem


def _gloss_stems(glosses: list[str]) -> set[str]:
    stems: set[str] = set()
    for gloss in glosses:
        for match in _WORD.finditer(_BRACKETED.sub(" ", gloss)):
            word = match.group(0).lower()
            if word in _STOPWORDS or len(word) < 2:
                continue
            stems.add(_stem(word))
    return stems


def find_translation_matches(translation: str, glosses: list[str]) -> list[dict]:
    """Character ranges of ``translation`` that match one of the meanings, merged when adjacent."""
    stems = _gloss_stems(glosses)
    if not stems or not translation:
        return []

    ranges: list[list[int]] = []
    for match in _WORD.finditer(translation):
        word = match.group(0).lower()
        if word in _STOPWORDS or _stem(word) not in stems:
            continue
        if ranges and translation[ranges[-1][1] : match.start()].strip() == "":
            ranges[-1][1] = match.end()  # two matching words in a row read as one phrase
        else:
            ranges.append([match.start(), match.end()])
    return [{"start": start, "end": end} for start, end in ranges]
