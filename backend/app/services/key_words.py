"""The key words of a song: the ones worth a card first.

A key word carries meaning (a noun, verb or adjective), is not yet on one of the learner's
cards, and comes back often in the song. The words sung most are the ones a learner hears
most, so they come first.
"""

from dataclasses import dataclass

from app.services.lyric_tokens import SEGMENTED_LANGUAGES, tokenize_line
from app.services.word_types import word_key

KEY_WORD_LIMIT = 8
KEY_KINDS = {"noun", "verb", "adjective", "adverb"}
# A word whose class is not known yet must at least be long enough not to be a linking word.
MIN_UNCLASSED_LENGTH = 5
MIN_WORD_LENGTH = 3


@dataclass(frozen=True)
class KeyWord:
    word: str  # as it is sung, which is how the card shows it
    line: str  # the first line it is sung in


@dataclass
class _Candidate:
    word: str
    line: str
    order: int
    count: int = 1
    classed: bool = True


def _strip_punctuation(token: str) -> str:
    start, end = 0, len(token)
    while start < end and not token[start].isalnum():
        start += 1
    while end > start and not token[end - 1].isalnum():
        end -= 1
    return token[start:end]


def pick_key_words(
    lyrics_body: str,
    language: str,
    card_words: set[str],
    kinds: dict[str, str] | None = None,
    limit: int = KEY_WORD_LIMIT,
) -> list[KeyWord]:
    """Up to ``limit`` key words the learner has no card for, the most sung first.

    ``kinds`` is the word class of each word where it is known (not needed for Japanese,
    whose words are classed as they are split).
    """
    kinds = kinds or {}
    found: dict[str, _Candidate] = {}
    for raw_line in lyrics_body.split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        if language in SEGMENTED_LANGUAGES:
            for token in tokenize_line(line, language):
                if not token.content or token.kind not in KEY_KINDS:
                    continue
                if len(token.text) < 2 and not token.text.isalpha():
                    continue
                if token.text in card_words or token.base in card_words:
                    continue
                seen = found.get(token.base)
                if seen:
                    seen.count += 1
                else:
                    found[token.base] = _Candidate(token.text, line, len(found))
            continue
        for part in line.split():
            key = word_key(part)
            if len(key) < MIN_WORD_LENGTH or key.isdigit() or key in card_words:
                continue
            kind = kinds.get(key)
            if kind is not None and kind not in KEY_KINDS:
                continue
            if kind is None and len(key) < MIN_UNCLASSED_LENGTH:
                continue
            seen = found.get(key)
            if seen:
                seen.count += 1
                continue
            word = _strip_punctuation(part)
            if word in card_words:
                continue
            found[key] = _Candidate(word, line, len(found), classed=kind is not None)
    ranked = sorted(found.values(), key=lambda c: (not c.classed, -c.count, c.order))
    return [KeyWord(c.word, c.line) for c in ranked[:limit]]
