"""When each lyric line is sung, read from the time-stamped (LRC) lyrics kept for a track."""

import re

from app.services.lyric_translation import lyric_line_key

_TIMESTAMP = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")


def parse_synced_lyrics(synced_lyrics: str | None) -> list[tuple[int, str]]:
    """(start in milliseconds, line text) for every sung line, in song order."""
    timed: list[tuple[int, str]] = []
    for raw in (synced_lyrics or "").splitlines():
        stamps = list(_TIMESTAMP.finditer(raw))
        if not stamps:
            continue
        text = lyric_line_key(_TIMESTAMP.sub("", raw))
        if not text:
            continue
        # A line can carry several stamps when it is sung more than once.
        for stamp in stamps:
            minutes, seconds, fraction = stamp.groups()
            millis = int((fraction or "0").ljust(3, "0")[:3])
            timed.append((int(minutes) * 60_000 + int(seconds) * 1000 + millis, text))
    timed.sort(key=lambda item: item[0])
    return timed



def _letters(text: str) -> str:
    """The line with only its letters and digits, for comparing across punctuation."""
    return "".join(char for char in text.casefold() if char.isalnum())


# A part of a timed line is never given a moment later than this after the line starts.
_LONGEST_LINE_MS = 12_000
# How far ahead of where the song has got to a timed line is looked for among the shown
# lines, how many shown lines one timed line may cover, and how alike they must be.
_LOOK_AHEAD = 8
_LONGEST_RUN = 4
_ALIKE = 0.6
_SKIP_COST = 0.02


def line_timings(lyrics_body: str | None, synced_lyrics: str | None) -> list[tuple[int, str]]:
    """When each line *as it is shown* is sung.

    The time-stamped lyrics are not always written like the shown ones: two shown lines as
    one ("first line, second line"), or the same words with other asides and spellings. Each
    stamp is matched, in song order, to the shown line or lines it is most like, and shared
    out over them by their length, so every shown line can be played from its own moment.
    """
    from difflib import SequenceMatcher

    timed = parse_synced_lyrics(synced_lyrics)
    shown = [key for raw in (lyrics_body or "").splitlines() if (key := lyric_line_key(raw))]
    shown_keys = set(shown)
    if not timed or not shown or all(text in shown_keys for _, text in timed):
        return timed
    shown_letters = [_letters(line) for line in shown]
    result: list[tuple[int, str]] = []
    cursor = 0
    for index, (start_ms, text) in enumerate(timed):
        wanted = _letters(text)
        best: tuple[float, int, int] | None = None
        for first in range(cursor, min(cursor + _LOOK_AHEAD, len(shown))) if wanted else ():
            joined = ""
            for last in range(first, min(first + _LONGEST_RUN, len(shown))):
                joined += shown_letters[last]
                if len(joined) > len(wanted) * 2:
                    break
                alike = SequenceMatcher(None, wanted, joined, autojunk=False).ratio()
                score = alike - _SKIP_COST * (first - cursor)
                if alike >= _ALIKE and (best is None or score > best[0]):
                    best = (score, first, last)
        if best is None:
            # Not where the song has got to (a chorus written out once, an aside): keep it
            # under its own words, which may still be a shown line elsewhere.
            result.append((start_ms, text))
            continue
        _, first, last = best
        cursor = last + 1
        next_ms = timed[index + 1][0] if index + 1 < len(timed) else start_ms + _LONGEST_LINE_MS
        span = max(0, min(next_ms - start_ms, _LONGEST_LINE_MS))
        total = sum(len(shown_letters[part]) for part in range(first, last + 1)) or 1
        sung = 0
        for part in range(first, last + 1):
            result.append((start_ms + span * sung // total, shown[part]))
            sung += len(shown_letters[part])
    return result
