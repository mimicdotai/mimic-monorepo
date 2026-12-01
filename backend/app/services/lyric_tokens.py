"""Split Japanese lyric lines into words, so the app can offer real words to tap.

Other languages are split on spaces by the app itself and need nothing from here.
"""

from dataclasses import dataclass
from functools import lru_cache

from sudachipy import Dictionary, SplitMode

from app.services.lyric_translation import lyric_line_key

# A verb or adjective is shown together with the endings attached to it (こぼれ + て -> こぼれて).
_INFLECTED = {"動詞", "形容詞"}
_ATTACHED_ENDING = {"助動詞"}
_ATTACHED_PARTICLE_KIND = "接続助詞"
_NOT_WORDS = {"補助記号", "空白", "記号"}
_CONTENT = {"名詞", "動詞", "形容詞", "副詞", "形状詞", "代名詞", "感動詞", "連体詞"}
_KATAKANA_TO_HIRAGANA = {code: code - 0x60 for code in range(0x30A1, 0x30F7)}


@dataclass(frozen=True)
class LyricToken:
    text: str
    base: str  # dictionary form, used for look-ups
    reading: str | None
    tappable: bool
    content: bool  # carries meaning of its own (not a particle or ending), so worth matching


@lru_cache(maxsize=1)
def _tokenizer():
    return Dictionary(dict="small").tokenizer(mode=SplitMode.C)


def _hiragana(katakana: str) -> str:
    return katakana.translate(_KATAKANA_TO_HIRAGANA)


def _has_letters(text: str) -> bool:
    return any(char.isalnum() for char in text)


def tokenize_japanese_line(line: str) -> list[LyricToken]:
    """Words of one line; joining their ``text`` gives the line back exactly."""
    tokens: list[LyricToken] = []
    previous_inflected = False

    for morpheme in _tokenizer().tokenize(line):
        surface = morpheme.surface()
        if not surface:
            continue
        part_of_speech = morpheme.part_of_speech()
        kind, detail = part_of_speech[0], part_of_speech[1]
        is_word = kind not in _NOT_WORDS and _has_letters(surface)
        reading = _hiragana(morpheme.reading_form()) if is_word else ""

        attaches = kind in _ATTACHED_ENDING or (kind == "助詞" and detail == _ATTACHED_PARTICLE_KIND)
        if previous_inflected and attaches and tokens:
            head = tokens[-1]
            tokens[-1] = LyricToken(
                text=head.text + surface,
                base=head.base,
                reading=(head.reading or "") + reading or None,
                tappable=True,
                content=head.content,
            )
            continue

        tokens.append(
            LyricToken(
                text=surface,
                base=morpheme.dictionary_form() if is_word else surface,
                reading=reading or None,
                tappable=is_word,
                content=is_word and kind in _CONTENT,
            )
        )
        previous_inflected = kind in _INFLECTED

    return tokens


def tokenize_lyrics(lyrics_body: str, language: str | None) -> list[dict]:
    """Tokens for each distinct line of Japanese lyrics, keyed the way the app keys lines."""
    if (language or "").strip().lower() != "ja":
        return []
    lines: list[dict] = []
    seen: set[str] = set()
    for raw in lyrics_body.split("\n"):
        key = lyric_line_key(raw)
        if not key or key in seen:
            continue
        seen.add(key)
        lines.append(
            {
                "source": key,
                "tokens": [
                    {
                        "text": token.text,
                        "base": token.base,
                        "reading": token.reading,
                        "tappable": token.tappable,
                        "content": token.content,
                    }
                    for token in tokenize_japanese_line(key)
                ],
            }
        )
    return lines
