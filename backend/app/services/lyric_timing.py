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
