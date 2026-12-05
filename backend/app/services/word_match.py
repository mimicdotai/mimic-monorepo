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
    "up out off into over about than then there here very just also too "
    # Pronouns glued to a helper verb say nothing about a lyric word either.
    "i'd i'll i'm i've you'd you'll you're you've he'd he'll he's she'd she'll she's it's we'd we'll we're "
    "we've they'd they'll they're they've that's there's let's".split()
)


def _plain_word(word: str) -> str:
    return word.lower().replace("’", "'")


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


def has_content_word(text: str) -> bool:
    """True when the text has at least one word that carries meaning of its own."""
    return any(_plain_word(match.group(0)) not in _STOPWORDS for match in _WORD.finditer(text))


def gloss_words(glosses: list[str]) -> set[str]:
    """Every word used in the meanings, small words included, lower-cased."""
    return {match.group(0).lower() for gloss in glosses for match in _WORD.finditer(_BRACKETED.sub(" ", gloss))}


def words_of(text: str) -> list[str]:
    return [match.group(0).lower() for match in _WORD.finditer(text)]


def find_phrase_matches(translation: str, phrase: str) -> list[dict]:
    """Where the words of ``phrase`` appear in ``translation``, in any form.

    Stricter than matching dictionary meanings: every meaningful word of the phrase has to be
    there, otherwise the translation says it some other way and nothing is reported.
    """
    wanted = _gloss_stems([phrase])
    if not wanted or not translation:
        return []
    found: set[str] = set()
    ranges: list[dict] = []
    for match in _WORD.finditer(translation):
        word = match.group(0).lower()
        stem = _stem(word)
        if word in _STOPWORDS or stem not in wanted:
            continue
        found.add(stem)
        ranges.append({"start": match.start(), "end": match.end()})
    return ranges if found == wanted else []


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


def find_literal_match(translation: str, meanings: list[str]) -> list[dict]:
    """Where one of the meanings stands in the translation word for word.

    The other matchers skip small words, so a meaning made only of small words ("do it",
    "to me") is never found by them. This looks for the meaning exactly as written, as whole
    words, and reports its first place.
    """
    if not translation:
        return []
    for meaning in meanings:
        for option in re.split(r"[;,/]", _BRACKETED.sub(" ", meaning or "")):
            words = [match.group(0) for match in _WORD.finditer(option)]
            if words and words[0].lower() == "to" and len(words) > 1:
                words = words[1:]  # "to do" is said as "do" in a sentence
            if not words:
                continue
            pattern = r"(?<!\w)" + r"\W+".join(re.escape(word) for word in words) + r"(?!\w)"
            found = re.search(pattern, translation, re.IGNORECASE)
            if found:
                return [{"start": found.start(), "end": found.end()}]
    return []
