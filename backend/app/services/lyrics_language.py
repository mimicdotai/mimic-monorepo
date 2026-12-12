"""Detect the language of a lyric body (the lyrics provider does not supply one).

Approach: clean the text, decide by Unicode script where the script is conclusive (kana -> ja,
Hangul -> ko, Han without kana -> zh), otherwise ask py3langid and accept its answer only above a
confidence threshold. Returns an ISO 639-1 code or ``None`` ("unknown").

Requires: py3langid>=0.4,<0.5 (pulls numpy>=2).
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import NamedTuple

from py3langid.langid import MODEL_FILE, LanguageIdentifier  # type: ignore[import-untyped]

from app.data.supported_languages import SUPPORTED_LANGUAGE_CODES

# The languages people study get the benefit of the doubt when the model is only fairly sure.
STUDY_LANGUAGES: frozenset[str] = SUPPORTED_LANGUAGE_CODES

# py3langid reports Bokmal as "no" and Nynorsk as "nn"; the app has one Norwegian code.
# Malay and Indonesian are close enough that the model mixes them up; the app studies Indonesian.
_FOLD: dict[str, str] = {"nn": "no", "nb": "no", "ms": "id"}

MIN_LETTERS = 20  # fewer letters than this is not enough evidence -> None
MAX_CHARS = 20_000  # cap on the text handed to the classifier
KANA_MIN_SHARE = 0.10  # share of letters that are kana -> "ja"
SCRIPT_MIN_SHARE = 0.20  # share of letters in Devanagari / Hangul / Han to take that branch
STUDY_MIN_CONFIDENCE = 0.50  # a study language must be more likely than everything else combined
OTHER_MIN_CONFIDENCE = 0.90  # any other language is only stored when the model is near-certain


def _chars(*ranges: tuple[int, int]) -> str:
    """Regex character class for inclusive code point ranges."""
    return "[" + "".join(f"{chr(low)}-{chr(high)}" for low, high in ranges) + "]"


_KANA = re.compile(
    _chars((0x3041, 0x3096), (0x309D, 0x309F), (0x30A1, 0x30FA), (0x30FD, 0x30FF), (0x31F0, 0x31FF), (0xFF66, 0xFF9D))
)
_HAN = re.compile(_chars((0x3005, 0x3005), (0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF)))
_HANGUL = re.compile(_chars((0x1100, 0x11FF), (0x3130, 0x318F), (0xAC00, 0xD7A3)))
# Devanagari letters and vowel signs; danda (0964-0965) and digits (0966-096F) are left out.
_DEVANAGARI = re.compile(_chars((0x0900, 0x0963), (0x0970, 0x097F)))
_DEVANAGARI_WORD = re.compile(_chars((0x0900, 0x0963), (0x0970, 0x097F)) + "+")

_MUSIXMATCH_FOOTER = re.compile(r"\*{5,}\s*This Lyrics is NOT for Commercial use.*", re.IGNORECASE | re.DOTALL)
# [00:12.34] timestamps, [ti:...] / [ar:...] id tags and <00:12.34> word timestamps left in plain lyrics
_LRC_TAG = re.compile(r"\[(?:\d{1,3}:\d{2}(?:[.:]\d{1,3})?|[A-Za-z#]{1,10}:[^\]\n]*)\]|<\d{1,3}:\d{2}(?:[.:]\d{1,3})?>")
_SECTION = re.compile(r"\[[^\]\n]{0,40}\]")  # [Chorus], [Verse 2] ...
_COLON = "[:" + chr(0xFF1A) + "]"
_CREDIT = re.compile(
    r"^(?:作词|作詞|作曲|编曲|編曲|制作人|製作人|词|詞|曲|lyrics(?: by)?|written by|composed by|composer|lyricist|"
    r"produced by|producer|music(?: by)?|arranged by)\s*" + _COLON,
    re.IGNORECASE,
)
_SPACES = re.compile(r"[^\S\n]+")  # any run of whitespace except newlines (includes the ideographic space)
_ISO_639_1 = re.compile(r"^[a-z]{2}$")


class LanguageGuess(NamedTuple):
    code: str | None  # ISO 639-1 code to store, or None when unknown
    confidence: float  # 1.0 for script decisions, model probability otherwise
    method: str  # "script" | "model" | "too_short" | "low_confidence"
    candidate: str | None  # best raw candidate even when rejected (for logging)


def clean_lyrics_for_detection(text: str) -> str:
    """Drop LRC timestamps/tags, section markers, credit lines, the Musixmatch footer and repeated lines."""
    text = unicodedata.normalize("NFC", text)
    text = _MUSIXMATCH_FOOTER.sub(" ", text)
    text = _LRC_TAG.sub(" ", text)
    text = _SECTION.sub(" ", text)
    lines: list[str] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        line = _SPACES.sub(" ", raw).strip()
        if not line or _CREDIT.match(line):
            continue
        key = line.casefold()
        if key in seen:  # choruses repeat; one copy is enough and keeps English hooks from dominating
            continue
        seen.add(key)
        lines.append(line)
    return "\n".join(lines)[:MAX_CHARS]


@lru_cache(maxsize=1)
def _identifier() -> LanguageIdentifier:
    # norm_probs=True gives calibrated probabilities; the model (4.6 MB) loads once, in ~0.5 s.
    return LanguageIdentifier.from_model_file(MODEL_FILE, norm_probs=True)


def _classify(text: str, study_languages: frozenset[str]) -> LanguageGuess:
    scores: dict[str, float] = {}
    for code, prob in _identifier().rank(text)[:10]:
        code = _FOLD.get(code, code)
        scores[code] = scores.get(code, 0.0) + float(prob)
    code, confidence = max(scores.items(), key=lambda item: item[1])
    if code in study_languages:
        accepted = confidence >= STUDY_MIN_CONFIDENCE
    else:
        accepted = confidence >= OTHER_MIN_CONFIDENCE and _ISO_639_1.match(code) is not None
    if accepted:
        return LanguageGuess(code, confidence, "model", code)
    return LanguageGuess(None, confidence, "low_confidence", code)


def guess_lyrics_language(text: str | None, study_languages: frozenset[str] = STUDY_LANGUAGES) -> LanguageGuess:
    """Detailed result (use this one when you want to log why a lyric got no language)."""
    cleaned = clean_lyrics_for_detection(text or "")
    kana = len(_KANA.findall(cleaned))
    han = len(_HAN.findall(cleaned))
    hangul = len(_HANGUL.findall(cleaned))
    devanagari = len(_DEVANAGARI.findall(cleaned))
    rest = _DEVANAGARI.sub("", _HANGUL.sub("", _HAN.sub("", _KANA.sub("", cleaned))))
    letters = kana + han + hangul + devanagari + sum(1 for ch in rest if ch.isalpha())
    if letters < MIN_LETTERS:
        return LanguageGuess(None, 0.0, "too_short", None)

    if devanagari / letters >= SCRIPT_MIN_SHARE:
        # Nepali, Hindi and Marathi share the script: let the model decide on the Devanagari words only,
        # so a romanised copy or English lines in the same record cannot outvote them.
        devanagari_text = "\n".join(" ".join(_DEVANAGARI_WORD.findall(line)) for line in cleaned.splitlines())
        return _classify(devanagari_text, study_languages)
    if kana / letters >= KANA_MIN_SHARE:
        return LanguageGuess("ja", 1.0, "script", "ja")
    if hangul / letters >= SCRIPT_MIN_SHARE:
        return LanguageGuess("ko", 1.0, "script", "ko")
    if han / letters >= SCRIPT_MIN_SHARE:
        return LanguageGuess("zh", 1.0, "script", "zh")
    return _classify(cleaned, study_languages)


def detect_lyrics_language(text: str | None, study_languages: frozenset[str] = STUDY_LANGUAGES) -> str | None:
    """ISO 639-1 code for ``track_lyrics.lyrics_language``, or None when the language is not known."""
    return guess_lyrics_language(text, study_languages).code
