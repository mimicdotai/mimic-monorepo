"""Lyric lines written out in Latin letters, for languages that use another script.

Japanese (romaji), Chinese (pinyin), Korean, Russian, Ukrainian and Nepali. Everything is
worked out here, with no network. The result is a reading aid for learners: it follows the
usual romanisation of each language, not every fine point of pronunciation.
"""

import re
import unicodedata

from app.services.lyric_translation import lyric_line_key

ROMANIZED_LANGUAGES = frozenset({"ja", "zh", "ko", "ru", "uk", "ne"})

# Punctuation of these scripts, as it is written with Latin letters.
_PUNCTUATION = str.maketrans(
    {
        "、": ",", "。": ".", "，": ",", "！": "!", "？": "?", "：": ":", "；": ";",
        "「": '"', "」": '"', "『": '"', "』": '"', "（": "(", "）": ")", "〜": "~",
        "…": "...", "・": " ", "　": " ", "《": '"', "》": '"', "“": '"', "”": '"',
        "।": ".", "॥": ".",
    }
)
_OPENING = '("'


def _tidy(text: str) -> str:
    """Single spaces, and no space before closing punctuation."""
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([,.!?:;)])", r"\1", text)
    return re.sub(r"\(\s+", "(", text)


# --- Japanese -----------------------------------------------------------------------------

_PARTICLE_SOUNDS = {"は": "wa", "へ": "e", "を": "o"}
# Words the splitter reads the formal way, as they are said in songs.
_EVERYDAY_READINGS = {"私": "watashi"}


def _is_japanese(char: str) -> bool:
    code = ord(char)
    return 0x3040 <= code <= 0x30FF or 0x3400 <= code <= 0x4DBF or 0x4E00 <= code <= 0x9FFF


def _has_kana(text: str) -> bool:
    return any(0x3040 <= ord(char) <= 0x30FF for char in text)


def _kana_to_romaji(kana: str) -> str:
    from app.services.readings import _converter

    romaji = "".join(part["hepburn"] for part in _converter().convert(kana))
    # A long-vowel mark the converter left alone repeats the vowel before it.
    return re.sub(r"([aeiou])ー", r"\1\1", romaji).replace("ー", "")


def _japanese(line: str) -> str | None:
    if not any(_is_japanese(char) for char in line):
        return None
    from app.services.lyric_tokens import tokenize_japanese_line

    parts: list[str] = []
    for token in tokenize_japanese_line(line):
        text = token.text
        if not any(_is_japanese(char) for char in text):
            parts.append(text.translate(_PUNCTUATION))
        elif token.kind == "particle" and text in _PARTICLE_SOUNDS:
            parts.append(_PARTICLE_SOUNDS[text])
        elif text in _EVERYDAY_READINGS:
            parts.append(_EVERYDAY_READINGS[text])
        else:
            parts.append(_kana_to_romaji(token.reading or text))
    return _tidy(" ".join(parts))


# --- Chinese ------------------------------------------------------------------------------


def _chinese(line: str) -> str | None:
    from app.services.chinese import has_han, tokenize_chinese_line

    if not has_han(line):
        return None
    parts = [
        (token.reading if token.reading and has_han(token.text) else token.text.translate(_PUNCTUATION))
        for token in tokenize_chinese_line(line)
    ]
    return _tidy(" ".join(parts))


# --- Korean (Revised Romanization) ---------------------------------------------------------

_INITIALS = ["g", "kk", "n", "d", "tt", "r", "m", "b", "pp", "s", "ss", "", "j", "jj", "ch", "k", "t", "p", "h"]
_VOWELS = [
    "a", "ae", "ya", "yae", "eo", "e", "yeo", "ye", "o", "wa", "wae", "oe", "yo", "u", "wo",
    "we", "wi", "yu", "eu", "ui", "i",
]
# Each final consonant as (sound at the end of a syllable, initial it becomes before a vowel,
# what stays behind as the final when it moves on).
_FINALS = [
    ("", None, ""), ("k", 0, ""), ("k", 1, ""), ("k", 9, "k"), ("n", 2, ""), ("n", 12, "n"),
    ("n", 2, ""), ("t", 3, ""), ("l", 5, ""), ("k", 0, "l"), ("m", 6, "l"), ("l", 7, "l"),
    ("l", 9, "l"), ("l", 16, "l"), ("p", 17, "l"), ("l", 5, ""), ("m", 6, ""), ("p", 7, ""),
    ("p", 9, "p"), ("t", 9, ""), ("t", 10, ""), ("ng", None, "ng"), ("t", 12, ""), ("t", 14, ""),
    ("k", 15, ""), ("t", 16, ""), ("p", 17, ""), ("t", None, ""),
]
_NASAL_FINAL = {"k": "ng", "t": "n", "p": "m"}
_IEUNG, _HIEUT_FINALS = 11, {27, 6, 15}  # ㅎ, ㄶ, ㅀ are silent before a vowel


def _is_hangul(char: str) -> bool:
    return 0xAC00 <= ord(char) <= 0xD7A3


def _korean_word(word: str) -> str:
    syllables = []
    for char in word:
        index = ord(char) - 0xAC00
        syllables.append([index // 588, (index % 588) // 28, index % 28])

    out: list[str] = []
    carried: int | None = None  # an initial carried over from the syllable before
    for position, (initial, vowel, final) in enumerate(syllables):
        following = syllables[position + 1][0] if position + 1 < len(syllables) else None
        start = _INITIALS[carried if carried is not None else initial]
        carried = None

        sound, moves_as, stays = _FINALS[final]
        if final and following == _IEUNG:
            if final in _HIEUT_FINALS:
                sound = {27: "", 6: "n", 15: "l"}[final]
            elif moves_as is not None:
                # The final consonant is said at the start of the next syllable.
                carried, sound = moves_as, stays
                # ㄷ and ㅌ before "i" are said "j" and "ch".
                if _VOWELS[syllables[position + 1][1]] == "i" and final in (7, 25):
                    carried = 12 if final == 7 else 14
        elif final and following is not None:
            next_initial = _INITIALS[following]
            if next_initial in ("n", "m") and sound in _NASAL_FINAL:
                sound = _NASAL_FINAL[sound]
            elif next_initial == "r" and sound == "n":
                sound = "l"
        # ㄴ after ㄹ, and ㄹ after ㄹ or ㄴ, are said as a second "l".
        if start == "n" and out and out[-1].endswith("l"):
            start = "l"
        if start == "r" and out and out[-1].endswith(("l", "n")):
            if out[-1].endswith("n"):
                out[-1] = out[-1][:-1] + "l"
            start = "l"
        out.append(start + _VOWELS[vowel] + sound)
    return "".join(out)


def _korean(line: str) -> str | None:
    if not any(_is_hangul(char) for char in line):
        return None
    pieces = re.split(r"([\uAC00-\uD7A3]+)", line)
    return _tidy("".join(_korean_word(piece) if piece and _is_hangul(piece[0]) else piece for piece in pieces))


# --- Russian and Ukrainian ----------------------------------------------------------------

_RUSSIAN = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "zh", "з": "z",
    "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh",
    "щ": "shch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}
_UKRAINIAN = {
    **_RUSSIAN,
    "г": "h", "ґ": "g", "е": "e", "є": "ye", "и": "y", "і": "i", "ї": "yi", "й": "y",
    "щ": "shch", "ь": "", "'": "", "’": "", "ʼ": "",
}
_RUSSIAN_VOWELS = set("аеёиоуыэюяъь")


def _is_cyrillic(char: str) -> bool:
    return 0x0400 <= ord(char) <= 0x04FF


def _cyrillic(line: str, table: dict[str, str], russian: bool) -> str | None:
    if not any(_is_cyrillic(char) for char in line):
        return None
    out: list[str] = []
    previous = ""
    for position, char in enumerate(line):
        lower = char.lower()
        if lower in ("'", "’", "ʼ") and not (previous and _is_cyrillic(previous)):
            latin = char
        else:
            latin = table.get(lower)
        if latin is None:
            out.append(char)
        else:
            # Russian "е" is said "ye" at the start of a word and after a vowel.
            if russian and lower == "е" and (not previous.isalpha() or previous.lower() in _RUSSIAN_VOWELS):
                latin = "ye"
            if char != lower and latin:
                following = line[position + 1 : position + 2]
                latin = latin.upper() if following.isupper() else latin.capitalize()
            out.append(latin)
        previous = char
    return _tidy("".join(out))


# --- Nepali (Devanagari) ------------------------------------------------------------------

_DEVA_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng", "च": "ch", "छ": "chh", "ज": "j",
    "झ": "jh", "ञ": "ny", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t",
    "थ": "th", "द": "d", "ध": "dh", "न": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh",
    "म": "m", "य": "y", "र": "r", "ल": "l", "व": "w", "श": "sh", "ष": "sh", "स": "s", "ह": "h",
}
_DEVA_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ऋ": "ri", "ए": "e",
    "ऐ": "ai", "ओ": "o", "औ": "au",
}
_DEVA_SIGNS = {
    "ा": "aa", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri", "े": "e", "ै": "ai",
    "ो": "o", "ौ": "au",
}
_DEVA_DIGITS = {chr(0x0966 + value): str(value) for value in range(10)}
_VIRAMA, _ANUSVARA, _CHANDRABINDU, _VISARGA, _NUKTA = "्", "ं", "ँ", "ः", "़"


def _is_devanagari(char: str) -> bool:
    return 0x0900 <= ord(char) <= 0x097F


def _devanagari_word(word: str) -> str:
    out: list[str] = []
    length = len(word)
    for position, char in enumerate(word):
        following = word[position + 1] if position + 1 < length else ""
        if char in _DEVA_CONSONANTS:
            out.append(_DEVA_CONSONANTS[char])
            if following == _NUKTA:
                following = word[position + 2] if position + 2 < length else ""
            # A consonant carries an "a" unless a vowel sign or a joining mark follows. The
            # "a" of a word's last consonant is left unsaid, except in one-consonant words.
            if following in _DEVA_SIGNS or following == _VIRAMA:
                continue
            last = all(mark in (_ANUSVARA, _CHANDRABINDU, _VISARGA) for mark in word[position + 1 :])
            if last and following == "" and len(out) > 1:
                continue
            out.append("a")
        elif char in _DEVA_VOWELS:
            out.append(_DEVA_VOWELS[char])
        elif char in _DEVA_SIGNS:
            out.append(_DEVA_SIGNS[char])
        elif char in (_ANUSVARA, _CHANDRABINDU):
            out.append("n")
        elif char == _VISARGA:
            out.append("h")
        elif char in _DEVA_DIGITS:
            out.append(_DEVA_DIGITS[char])
    return "".join(out)


def _nepali(line: str) -> str | None:
    if not any(_is_devanagari(char) for char in line):
        return None
    line = unicodedata.normalize("NFC", line).translate(_PUNCTUATION)
    pieces = re.split(r"([\u0900-\u097F]+)", line)
    return _tidy("".join(_devanagari_word(piece) if piece and _is_devanagari(piece[0]) else piece for piece in pieces))


# --- All languages ------------------------------------------------------------------------


def romanize_line(line: str, language: str) -> str | None:
    """The line in Latin letters; None when it has nothing in the language's own script."""
    if language == "ja":
        return _japanese(line)
    if language == "zh":
        return _chinese(line)
    if language == "ko":
        return _korean(line)
    if language == "ru":
        return _cyrillic(line, _RUSSIAN, russian=True)
    if language == "uk":
        return _cyrillic(line, _UKRAINIAN, russian=False)
    if language == "ne":
        return _nepali(line)
    return None


def romanize_lyrics(lyrics_body: str, language: str | None) -> list[dict]:
    """Each distinct line of the lyrics in Latin letters, keyed the way the app keys lines."""
    language = (language or "").strip().lower()
    if language not in ROMANIZED_LANGUAGES:
        return []
    lines: list[dict] = []
    seen: set[str] = set()
    for raw in lyrics_body.split("\n"):
        key = lyric_line_key(raw)
        if not key or key in seen:
            continue
        seen.add(key)
        text = romanize_line(key, language)
        if text and text.lower() != key.lower():
            lines.append({"source": key, "text": text})
    return lines


def romanize_card(front_word: str, reading: str | None, language: str | None) -> str | None:
    """A flashcard's front in Latin letters; None when it is, or its reading is, already so."""
    language = (language or "").strip().lower()
    if language not in ROMANIZED_LANGUAGES:
        return None
    reading = (reading or "").strip()
    if language == "zh" and reading:
        return None  # the reading is pinyin already
    if language == "ja" and reading and _has_kana(reading):
        text = _tidy(_kana_to_romaji(reading))
    else:
        text = romanize_line(front_word.strip(), language)
    return text if text and text.lower() != front_word.strip().lower() else None


def romanized_selection(
    line: str, selected: str, prefix: str | None, language: str | None
) -> tuple[str, list[tuple[int, int]]] | None:
    """Where a selected word or phrase of a lyric line sits in the line's romanisation.

    Returns the romanised line, as the app shows it, and the (start, end) of the selection in
    it; None when the line is not romanised or the selection cannot be placed with certainty.
    ``prefix`` is the line's text before the selection.
    """
    from app.services.word_alignment import locate_span

    language = (language or "").strip().lower()
    if language not in ROMANIZED_LANGUAGES:
        return None
    key = lyric_line_key(line)
    whole = romanize_line(key, language) if key else None
    if not whole or not selected.strip():
        return None
    span = locate_span(key, selected, prefix)
    if span is None:
        return None
    low = whole.lower()

    def edges_ok(start: int, end: int) -> bool:
        # A selection is whole words of the romanised line, never part of one.
        before = low[start - 1] if start > 0 else " "
        after = low[end] if end < len(low) else " "
        return not before.isalnum() and not after.isalnum()

    # Read in its place: the line up to the selection, and up to its end. A word read by what
    # stands around it (は as "wa") comes out as it does in the whole line.
    before = (romanize_line(key[: span[0]], language) or "").strip().lower() if key[: span[0]].strip() else ""
    through = (romanize_line(key[: span[1]], language) or "").strip().lower()
    if through and low.startswith(through) and through.startswith(before):
        start = len(before)
        while start < len(through) and not through[start].isalnum():
            start += 1
        if start < len(through) and edges_ok(start, len(through)):
            return whole, [(start, len(through))]
    # Otherwise the selection read by itself, at the place it has among its repeats.
    alone = (romanize_line(key[span[0] : span[1]], language) or "").strip().lower()
    if not alone:
        return None
    places = [
        match.start()
        for match in re.finditer(re.escape(alone), low)
        if edges_ok(match.start(), match.start() + len(alone))
    ]
    if not places:
        return None
    earlier = key[: span[0]].count(key[span[0] : span[1]])
    start = places[earlier] if earlier < len(places) else places[0] if len(places) == 1 else None
    if start is None:
        return None
    return whole, [(start, start + len(alone))]
