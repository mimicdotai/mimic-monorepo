"""Which part of a line's English translation says a chosen lyric word or phrase.

DeepL keeps XML tags in place while it translates. So the chosen text is wrapped in a tag, the
line is translated once more, and the tag comes back around the English words that carry its
meaning. The line shown in the app was translated by the same service, so the wording is usually
identical and the marked characters can be used as they are. When the wording differs, the marked
words are looked for in the shown translation instead, and nothing is reported if they are not
there.
"""

import html
import logging
import re
from collections import OrderedDict
from dataclasses import dataclass

import httpx

from app.config import get_settings
from app.services.translation import DEEPL_SOURCE_LANGUAGES, translation_provider_name
from app.services.word_match import (
    find_phrase_matches,
    find_translation_matches,
    gloss_words,
    has_content_word,
    words_of,
)

logger = logging.getLogger(__name__)

_MARK = "m"
_MARK_OPEN = f"<{_MARK}>"
_MARK_CLOSE = f"</{_MARK}>"
_MARK_SPLIT = re.compile(rf"(</?{_MARK}>)")
_SPACE = re.compile(r"\s+")
_EDGE = " \t\n.,;:!?\"“”()[]…—–-"
_WORD_CHAR = "[A-Za-z0-9]"
_CLAUSE_BREAK = re.compile(r"[,;:—–]|\s-\s")
# Kept short: the word panel waits for this, and the dictionary can stand in for it.
REQUEST_TIMEOUT_SECONDS = 5.0
MAX_CACHE_ENTRIES = 4000


@dataclass(frozen=True)
class MarkedTranslation:
    """A translated line, and the character ranges of it that came back inside the mark."""

    text: str
    spans: tuple[tuple[int, int], ...]


_cache: OrderedDict[tuple[str, str, int, int], MarkedTranslation] = OrderedDict()


def _advance(text: str, index: int, count: int) -> int | None:
    """The index just past ``count`` more non-space characters, or None if the text ends first."""
    while count > 0:
        if index >= len(text):
            return None
        if not text[index].isspace():
            count -= 1
        index += 1
    return index


def locate_span(line: str, selected: str, prefix: str | None = None) -> tuple[int, int] | None:
    """Where ``selected`` sits in ``line``, as (start, end).

    ``prefix`` is the line's text before the selection, which tells a repeated word apart.
    Differences in spacing between the three are ignored.
    """
    wanted = _SPACE.sub("", selected)
    if not wanted:
        return None

    if prefix is not None:
        start = _advance(line, 0, len(_SPACE.sub("", prefix)))
        if start is not None:
            while start < len(line) and line[start].isspace():
                start += 1
            end = _advance(line, start, len(wanted))
            if end is not None and _SPACE.sub("", line[start:end]) == wanted:
                return start, end

    plain = selected.strip()
    start = line.find(plain)
    return (start, start + len(plain)) if start >= 0 else None


def mark_line(line: str, start: int, end: int) -> str:
    """The line as XML text with characters start..end wrapped in the mark."""
    before, inside, after = (html.escape(part, quote=False) for part in (line[:start], line[start:end], line[end:]))
    return f"{before}{_MARK_OPEN}{inside}{_MARK_CLOSE}{after}"


def _in_word(text: str, index: int) -> bool:
    """True when the characters on both sides of ``index`` belong to the same word."""
    if index <= 0 or index >= len(text):
        return False
    before, after = text[index - 1], text[index]
    joins = "'’"
    return (before.isalnum() or before in joins) and (after.isalnum() or after in joins)


def _snap_to_words(text: str, start: int, end: int) -> tuple[int, int]:
    """Keep a mark from starting or ending in the middle of a word.

    A mark that opens inside a word ("I<m>'ll bail</m>") drops that fragment; one that closes
    inside a word grows to the end of it.
    """
    if _in_word(text, start):
        while start < end and not text[start].isspace():
            start += 1
        while start < end and text[start].isspace():
            start += 1
    while end > start and _in_word(text, end):
        end += 1
    return start, end


def parse_marked(translated: str) -> MarkedTranslation:
    """Take the marks out of a translated line, remembering what they surrounded."""
    pieces: list[str] = []
    spans: list[tuple[int, int]] = []
    length = 0
    depth = 0
    opened_at = 0
    for part in _MARK_SPLIT.split(translated):
        if part == _MARK_OPEN:
            if depth == 0:
                opened_at = length
            depth += 1
        elif part == _MARK_CLOSE:
            if depth > 0:
                depth -= 1
                if depth == 0:
                    spans.append((opened_at, length))
        elif part:
            text = html.unescape(part)
            pieces.append(text)
            length += len(text)

    full = "".join(pieces)
    text = full.strip()
    lead = len(full) - len(full.lstrip())
    cleaned: list[tuple[int, int]] = []
    for start, end in spans:
        start = max(0, start - lead)
        end = min(len(text), end - lead)
        # A mark often swallows the comma or space next to the words it is about.
        while start < end and text[start] in _EDGE:
            start += 1
        while end > start and text[end - 1] in _EDGE:
            end -= 1
        start, end = _snap_to_words(text, start, end)
        if start < end:
            cleaned.append((start, end))
    return MarkedTranslation(text=text, spans=tuple(cleaned))


def _find_segment(text: str, segment: str, relative: float) -> tuple[int, int] | None:
    """``segment`` as whole words in ``text``; of several, the one nearest the expected place."""
    pattern = re.compile(rf"(?<!{_WORD_CHAR}){re.escape(segment)}(?!{_WORD_CHAR})", re.IGNORECASE)
    best: tuple[float, int, int] | None = None
    for match in pattern.finditer(text):
        distance = abs(match.start() / max(1, len(text)) - relative)
        if best is None or distance < best[0]:
            best = (distance, match.start(), match.end())
    return (best[1], best[2]) if best else None


def _merge(ranges: list[tuple[int, int]], text: str) -> list[dict]:
    merged: list[list[int]] = []
    for start, end in sorted(ranges):
        if merged and (start <= merged[-1][1] or text[merged[-1][1] : start].strip() == ""):
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [{"start": start, "end": end} for start, end in merged]


def project_spans(marked: MarkedTranslation, shown: str) -> list[dict]:
    """The marked ranges as character ranges of ``shown``, the translation the app displays."""
    target = shown.strip()
    if not marked.spans or not target:
        return []
    offset = len(shown) - len(shown.lstrip())

    if len(marked.text) == len(target) and marked.text.lower() == target.lower():
        return _merge([(start + offset, end + offset) for start, end in marked.spans], shown)

    # The line was worded differently this time: only trust words that are in what is shown.
    ranges: list[tuple[int, int]] = []
    for start, end in marked.spans:
        segment = marked.text[start:end]
        if not has_content_word(segment):
            continue  # "the" or "of" would be found somewhere by accident
        found = _find_segment(shown, segment, start / max(1, len(marked.text)))
        if found is not None:
            ranges.append(found)
        else:
            ranges.extend((item["start"], item["end"]) for item in find_phrase_matches(shown, segment))
    return _merge(ranges, shown)


def _split_clauses(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Cut a range at commas, dashes and the like, dropping the punctuation itself."""
    pieces: list[tuple[int, int]] = []
    cursor = start
    for match in _CLAUSE_BREAK.finditer(text, start, end):
        pieces.append((cursor, match.start()))
        cursor = match.end()
    pieces.append((cursor, end))

    trimmed: list[tuple[int, int]] = []
    for piece_start, piece_end in pieces:
        while piece_start < piece_end and text[piece_start] in _EDGE:
            piece_start += 1
        while piece_end > piece_start and text[piece_end - 1] in _EDGE:
            piece_end -= 1
        if piece_start < piece_end:
            trimmed.append((piece_start, piece_end))
    return trimmed


def refine_word_spans(aligned: list[dict], shown: str, glosses: list[str]) -> list[dict]:
    """Tidy what the translator marked for a single word, with the dictionary as a cross-check.

    The translator sometimes marks a whole clause, a second unrelated spot, or - when the word
    has no counterpart in the translation - some arbitrary small word. So: a mark is cut at
    clause punctuation; small words on their own ("I", "in") only count when the dictionary
    lists them as a meaning; and where the dictionary's meanings appear in the line, they decide
    between several marks, or replace a mark that points somewhere else.
    """
    dictionary_ranges = find_translation_matches(shown, glosses)
    listed = gloss_words(glosses)

    pieces: list[tuple[int, int]] = []
    confirmed: list[tuple[int, int]] = []
    for item in aligned:
        for start, end in _split_clauses(shown, item["start"], item["end"]):
            text = shown[start:end]
            if has_content_word(text):
                pieces.append((start, end))
                if any(start < found["end"] and found["start"] < end for found in dictionary_ranges):
                    confirmed.append((start, end))
            elif all(word in listed for word in words_of(text)):
                pieces.append((start, end))
                confirmed.append((start, end))

    if confirmed:
        return _merge(confirmed if len(pieces) > 1 else pieces, shown)
    if dictionary_ranges:
        return dictionary_ranges
    return _merge(pieces, shown)


def alignment_available(language: str | None) -> bool:
    return get_settings().lyrics_may_be_translated and translation_provider_name(language) == "deepl"


async def align_selection(line: str, start: int, end: int, language: str) -> MarkedTranslation | None:
    """Translate ``line`` with characters start..end marked. None when unavailable or it failed."""
    if not alignment_available(language) or not 0 <= start < end <= len(line):
        return None
    key = (language, line, start, end)
    cached = _cache.get(key)
    if cached is not None:
        _cache.move_to_end(key)
        return cached

    settings = get_settings()
    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            response = await client.post(
                f"{settings.deepl_api_url.rstrip('/')}/v2/translate",
                headers={"Authorization": f"DeepL-Auth-Key {settings.deepl_api_key}"},
                json={
                    "text": [mark_line(line, start, end)],
                    "source_lang": DEEPL_SOURCE_LANGUAGES[language],
                    "target_lang": "EN-US",
                    "tag_handling": "xml",
                },
            )
        if response.is_error:
            logger.warning("DeepL alignment answered %s", response.status_code)
            return None
        translations = response.json().get("translations") or []
        text = translations[0].get("text") if translations and isinstance(translations[0], dict) else None
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("DeepL alignment request failed: %r", exc)
        return None
    if not isinstance(text, str) or not text.strip():
        return None

    marked = parse_marked(text)
    _cache[key] = marked
    if len(_cache) > MAX_CACHE_ENTRIES:
        _cache.popitem(last=False)
    return marked
