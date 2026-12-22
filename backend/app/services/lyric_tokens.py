"""Split Japanese and Chinese lyric lines into words, so the app can offer real words to tap.

Other languages are split on spaces by the app itself and need nothing from here.
"""

import threading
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
# The word classes shown to learners, from the tokenizer's Japanese part-of-speech names.
_WORD_TYPES = {
    "名詞": "noun",
    "代名詞": "pronoun",
    "動詞": "verb",
    "形容詞": "adjective",
    "形状詞": "adjective",
    "連体詞": "adjective",
    "副詞": "adverb",
    "助詞": "particle",
    "助動詞": "particle",
    "接続詞": "conjunction",
    "感動詞": "interjection",
}
_KATAKANA_TO_HIRAGANA = {code: code - 0x60 for code in range(0x30A1, 0x30F7)}


@dataclass(frozen=True)
class LyricToken:
    text: str
    base: str  # dictionary form, used for look-ups
    reading: str | None
    tappable: bool
    content: bool  # carries meaning of its own (not a particle or ending), so worth matching
    kind: str | None = None  # word class for learners: "noun", "verb", ... None if not a word
    # How easy the word is to look up ("clear", "several", "unknown"). Chinese only: it is
    # rated from the dictionary kept here. Japanese words are rated by the word-types answer.
    ease: str | None = None


_tokenizer_lock = threading.Lock()


@lru_cache(maxsize=1)
def _tokenizer():
    return Dictionary(dict="small").tokenizer(mode=SplitMode.C)


def _hiragana(katakana: str) -> str:
    return katakana.translate(_KATAKANA_TO_HIRAGANA)


def _has_letters(text: str) -> bool:
    return any(char.isalnum() for char in text)


def tokenize_japanese_line(line: str) -> list[LyricToken]:
    """Words of one line; joining their ``text`` gives the line back exactly."""
    # The tokenizer refuses to be used by two requests at once (it raises), and a song's
    # words and its romanisation are asked for at the same moment, so they take turns.
    with _tokenizer_lock:
        return _japanese_line_tokens(line)


def _japanese_line_tokens(line: str) -> list[LyricToken]:
    tokens: list[LyricToken] = []
    previous_inflected = False
    previous_kind = ""

    for morpheme in _tokenizer().tokenize(line):
        surface = morpheme.surface()
        if not surface:
            continue
        part_of_speech = morpheme.part_of_speech()
        kind, detail = part_of_speech[0], part_of_speech[1]
        is_word = kind not in _NOT_WORDS and _has_letters(surface)
        reading = _hiragana(morpheme.reading_form()) if is_word else ""

        attaches = kind in _ATTACHED_ENDING or (kind == "助詞" and detail == _ATTACHED_PARTICLE_KIND)
        head = tokens[-1] if tokens else None
        if head is not None and head.tappable:
            # する right after a noun makes it a verb (手渡 + し -> 手渡し...), and endings follow.
            noun_verb = previous_kind == "名詞" and kind == "動詞" and morpheme.dictionary_form() == "する"
            # 僕 + ら, 君 + たち: the suffix belongs to the word.
            suffix = kind == "接尾辞" and previous_kind in {"名詞", "代名詞"}
            # 思って + いる is one verb form, not two words.
            progressive = (
                previous_inflected
                and kind == "動詞"
                and detail == "非自立可能"
                and morpheme.dictionary_form() == "いる"
                and head.text.endswith(("て", "で"))
            )
            if noun_verb or suffix or progressive:
                tokens[-1] = LyricToken(
                    text=head.text + surface,
                    base=head.base + surface if suffix else head.base,
                    reading=(head.reading or "") + reading or None,
                    tappable=True,
                    content=True,
                    # 手渡 + し is a verb; 僕 + ら keeps the class of 僕.
                    kind=head.kind if suffix or progressive else "verb",
                )
                previous_inflected = not suffix
                previous_kind = kind if suffix else "動詞"
                continue
        if previous_inflected and attaches and tokens:
            head = tokens[-1]
            tokens[-1] = LyricToken(
                text=head.text + surface,
                base=head.base,
                reading=(head.reading or "") + reading or None,
                tappable=True,
                content=head.content,
                kind=head.kind,
            )
            continue

        tokens.append(
            LyricToken(
                text=surface,
                base=morpheme.dictionary_form() if is_word else surface,
                reading=reading or None,
                tappable=is_word,
                content=is_word and kind in _CONTENT,
                kind=_WORD_TYPES.get(kind, "other") if is_word else None,
            )
        )
        previous_inflected = kind in _INFLECTED
        previous_kind = kind

    return tokens


def japanese_word_kind(word: str, line: str | None = None) -> str | None:
    """The kind of word ("noun", "particle", ...) a Japanese word is in this line, or standing
    alone when no line is given or the word is not one of the line's words."""
    word = word.strip()
    if not word:
        return None
    if line:
        for token in tokenize_japanese_line(line):
            if token.text == word:
                return token.kind
    alone = [token for token in tokenize_japanese_line(word) if token.tappable]
    return alone[0].kind if len(alone) == 1 and alone[0].text == word else None


# Languages written without spaces between words, which are split into words here.
SEGMENTED_LANGUAGES = frozenset({"ja", "zh"})


def tokenize_line(line: str, language: str) -> list[LyricToken]:
    """Words of one line of a language written without spaces."""
    if language == "zh":
        from app.services.chinese import tokenize_chinese_line  # loads its dictionaries on first use

        return tokenize_chinese_line(line)
    return tokenize_japanese_line(line)


def tokenize_lyrics(lyrics_body: str, language: str | None) -> list[dict]:
    """Tokens for each distinct line of Japanese or Chinese lyrics, keyed the way the app keys lines."""
    language = (language or "").strip().lower()
    if language not in SEGMENTED_LANGUAGES:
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
                        "kind": token.kind,
                        "ease": token.ease,
                    }
                    for token in tokenize_line(key, language)
                ],
            }
        )
    return lines
