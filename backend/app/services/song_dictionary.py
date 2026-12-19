"""The dictionary of a learner's songs: the words sung most, and the lines they are sung in.

Only words that carry meaning are listed (nouns, verbs, adjectives, adverbs). A word counts
once per song for its rank, so a chorus repeated twenty times does not put it first: the top
of the list is what comes back from song to song.
"""

from dataclasses import dataclass, field

from app.services.dictionary_forms import _stems
from app.services.key_words import KEY_KINDS, _strip_punctuation
from app.services.lyric_tokens import SEGMENTED_LANGUAGES, tokenize_line
from app.services.lyric_translation import lyric_line_key
from app.services.romanization import ROMANIZED_LANGUAGES
from app.services.word_types import word_key

# A word whose class is not known must at least be long enough not to be a linking word.
MIN_UNCLASSED_LENGTH = 4
MIN_WORD_LENGTH = 2
MAX_LINES_PER_SONG = 2
MAX_SONGS_PER_WORD = 30


@dataclass(frozen=True)
class SongLyrics:
    spotify_track_id: str
    name: str
    artists: list[str]
    lyrics_body: str


@dataclass
class DictionaryWord:
    key: str
    word: str  # as it is shown: the dictionary form where the lyrics give one
    kind: str | None = None
    songs: int = 0
    lines: int = 0
    # Where it is sung: song id -> the first lines holding it.
    found: dict[str, list[str]] = field(default_factory=dict)
    # Line -> the word as it is sung there (笑ってた for 笑う), for marking it and making a card.
    sung: dict[str, str] = field(default_factory=dict)


def _line_words(line: str, language: str, kinds: dict[str, str]) -> list[tuple[str, str, str | None, str]]:
    """(key, word as shown, class, word as sung) for each word of the line worth listing."""
    words: list[tuple[str, str, str | None, str]] = []
    if language in SEGMENTED_LANGUAGES:
        for token in tokenize_line(line, language):
            if not token.content or token.kind not in KEY_KINDS:
                continue
            base = token.base or token.text
            if len(base) < 2 and not base.isalpha():
                continue
            words.append((base, base, token.kind, token.text))
        return words
    other_script = language in ROMANIZED_LANGUAGES
    for part in line.split():
        key = word_key(part)
        if len(key) < MIN_WORD_LENGTH or key.isdigit():
            continue
        if other_script and key.isascii():
            continue  # English sung in a Korean song is no Korean word
        kind = kinds.get(key)
        if kind is not None and kind not in KEY_KINDS:
            continue
        if kind is None and len(key) < MIN_UNCLASSED_LENGTH and not other_script:
            continue
        plain = _strip_punctuation(part)
        words.append((key, plain.lower() if not other_script else plain, kind, plain))
    return words


def build_dictionary(
    songs: list[SongLyrics], language: str, kinds: dict[str, str] | None = None
) -> list[DictionaryWord]:
    """Every listed word of the songs, the ones in the most songs first."""
    kinds = kinds or {}
    entries: dict[str, DictionaryWord] = {}
    for song in songs:
        seen_lines: set[str] = set()
        for raw in song.lyrics_body.split("\n"):
            line = lyric_line_key(raw)
            if not line or line in seen_lines:
                continue
            seen_lines.add(line)
            in_line: set[str] = set()
            for key, word, kind, as_sung in _line_words(line, language, kinds):
                if key in in_line:
                    continue
                in_line.add(key)
                entry = entries.get(key)
                if entry is None:
                    entry = entries[key] = DictionaryWord(key=key, word=word, kind=kind)
                entry.lines += 1
                lines = entry.found.setdefault(song.spotify_track_id, [])
                if len(lines) < MAX_LINES_PER_SONG:
                    lines.append(line)
                    entry.sung.setdefault(line, as_sung)
    if language == "ko":
        _fold_particles(entries)
    for entry in entries.values():
        entry.songs = len(entry.found)
    return sorted(entries.values(), key=lambda e: (-e.songs, -e.lines, e.word))


def _fold_particles(entries: dict[str, DictionaryWord]) -> None:
    """Count 사랑을 and 사랑이 under 사랑 when 사랑 is sung on its own somewhere too."""
    for key in sorted(entries, key=len, reverse=True):
        stem = next((s for s in _stems(key, "ko") if s in entries), None)
        if stem is None:
            continue
        sung, base = entries.pop(key), entries[stem]
        base.lines += sung.lines
        for track_id, lines in sung.found.items():
            kept = base.found.setdefault(track_id, [])
            kept.extend(line for line in lines if line not in kept and len(kept) < MAX_LINES_PER_SONG)
        for line, as_sung in sung.sung.items():
            base.sung.setdefault(line, as_sung)
