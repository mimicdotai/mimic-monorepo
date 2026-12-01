"""Kana readings for Japanese text, worked out locally (no network)."""

from functools import lru_cache

import pykakasi

_KANJI_RANGES = ((0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF))


@lru_cache(maxsize=1)
def _converter() -> pykakasi.kakasi:
    return pykakasi.kakasi()


def _has_kanji(text: str) -> bool:
    return any(low <= ord(char) <= high for char in text for low, high in _KANJI_RANGES)


def japanese_reading(text: str) -> str | None:
    """Hiragana reading of text that contains kanji; None when there is nothing to read out."""
    if not _has_kanji(text):
        return None
    reading = "".join(part["hira"] for part in _converter().convert(text)).strip()
    return reading or None
