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


# --- the reading of the word as it stands on a card ------------------------------------------
#
# A dictionary gives the reading of a word's dictionary form: わすれる for 忘れる. A card for
# 忘れて, as it is sung, is read わすれて, and that is what stands under it.


def _as_hiragana(text: str) -> str:
    return "".join(chr(ord(char) - 0x60) if "ァ" <= char <= "ヶ" else char for char in text)


def _is_kana(char: str) -> bool:
    return "ぁ" <= char <= "ゖ" or char == "ー"


def reading_fits(word: str, reading: str | None) -> bool:
    """Whether a reading can be this word's: the kana written in the word are in the reading,
    in their places. わすれて fits 忘れて, and わすれる, the dictionary form's, does not."""
    if not reading:
        return False
    import re

    pattern = ""
    for char in _as_hiragana(word.strip()):
        if _is_kana(char):
            pattern += re.escape(char)
        elif not pattern.endswith(".+"):
            pattern += ".+"  # one kanji or several, read as at least one kana
    return re.fullmatch(pattern, _as_hiragana(reading.strip())) is not None


def sung_reading(word: str) -> str | None:
    """The reading of a word as it is written here, conjugated or not; None for a word
    without kanji, which needs none."""
    if not _has_kanji(word):
        return None
    try:
        from app.services.lyric_tokens import _hiragana, _tokenizer

        said = "".join(_hiragana(part.reading_form()) for part in _tokenizer().tokenize(word)).strip()
    except Exception:  # noqa: BLE001 - the simpler reader below still reads it
        said = ""
    if said and reading_fits(word, said):
        return said
    simple = japanese_reading(word)
    return simple if reading_fits(word, simple) else (said or simple)


def reading_for_card(word: str, reading: str | None, language: str | None) -> str | None:
    """A card's reading: the one given where it is the word's own (今日 read きょう, which no
    reader could tell from こんにち), and otherwise the word's reading as written."""
    if language != "ja" or not word or not _has_kanji(word):
        return reading
    if reading_fits(word, reading):
        return reading
    return sung_reading(word) or reading
