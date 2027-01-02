"""Fixed expressions in a lyric line: several words that mean one thing together.

"de vez en cuando" is "occasionally"; none of its four words says that alone, and a dictionary
gives "when" for "cuando". So when a tapped word's own meanings are nowhere in the line's
translation, the line is checked once for such expressions, and the word is explained as part
of the one it belongs to.
"""

import logging
import re
from collections import OrderedDict
from dataclasses import dataclass

from app.config import get_settings
from app.services.openai_client import _ask_json

logger = logging.getLogger(__name__)

MAX_WORDS = 6
MAX_MEANING_LENGTH = 60
MAX_CACHE_ENTRIES = 3000
_WORD = re.compile(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*")


@dataclass(frozen=True)
class Expression:
    text: str
    meaning: str
    # Where it sits in the line.
    start: int
    end: int


_cache: OrderedDict[tuple[str, str], tuple[Expression, ...]] = OrderedDict()

_PROMPT = (
    "You help language learners read song lyrics. You get one lyric line, its language code and "
    "its English translation. List the fixed multi-word expressions in the line: idioms, set "
    "phrases, phrasal verbs and compound function words whose meaning is not the sum of their "
    'words (Spanish "de vez en cuando" = occasionally, "tal vez" = maybe; French "tout à '
    'coup" = suddenly). Do not list ordinary word groups that mean what their words say, a '
    "verb with its subject or object, or anything a learner could translate word by word. "
    "Most lines have none. Copy each expression exactly as written in the line, two to six "
    "words that stand next to each other, and give its meaning in this line in a few English "
    'words. Return ONLY valid JSON: {"expressions": [{"text": "<as in the line>", "meaning": '
    '"<English>"}]}. An empty list when there are none.'
)


def _occurrences(line: str, text: str) -> list[tuple[int, int]]:
    """Where ``text`` stands in ``line`` as whole words, ignoring letter case."""
    found = []
    lowered, wanted = line.lower(), text.lower()
    at = lowered.find(wanted)
    while at >= 0:
        end = at + len(wanted)
        before = line[at - 1] if at > 0 else " "
        after = line[end] if end < len(line) else " "
        if not before.isalnum() and not after.isalnum():
            found.append((at, end))
        at = lowered.find(wanted, at + 1)
    return found


def clean_expressions(line: str, items: object) -> tuple[Expression, ...]:
    """Keep only what really is in the line: the model's answer is checked, never trusted."""
    kept: list[Expression] = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        text, meaning = item.get("text"), item.get("meaning")
        if not isinstance(text, str) or not isinstance(meaning, str):
            continue
        text = " ".join(text.split()).strip(" .,;:!?¡¿\"“”")
        meaning = " ".join(meaning.split()).strip(" .")
        words = _WORD.findall(text)
        if not 2 <= len(words) <= MAX_WORDS or not meaning or len(meaning) > MAX_MEANING_LENGTH:
            continue
        if len(words) >= len(_WORD.findall(line)):
            continue  # the whole line is a line, not an expression in it
        for start, end in _occurrences(line, text):
            kept.append(Expression(text=line[start:end], meaning=meaning, start=start, end=end))
    return tuple(kept)


async def line_expressions(line: str, translation: str, language: str) -> tuple[Expression, ...]:
    """The fixed expressions of a line. Asked once a line and remembered; empty when the
    model is unavailable."""
    if not get_settings().lyrics_may_be_translated:
        return ()  # lyric lines are not sent to the model
    key = (language, line)
    cached = _cache.get(key)
    if cached is not None:
        _cache.move_to_end(key)
        return cached
    data = await _ask_json(
        _PROMPT,
        {"lyric_line": line, "language_code": language, "line_translation": translation},
        "Line expressions",
    )
    if data is None:
        return ()  # not remembered: the model may answer next time
    found = clean_expressions(line, data.get("expressions"))
    _cache[key] = found
    if len(_cache) > MAX_CACHE_ENTRIES:
        _cache.popitem(last=False)
    return found


def expression_around(expressions: tuple[Expression, ...], start: int, end: int) -> Expression | None:
    """The expression a selection at start..end is part of, when it is only a part of it."""
    for expression in expressions:
        if expression.start <= start and end <= expression.end and (end - start) < (expression.end - expression.start):
            return expression
    return None
