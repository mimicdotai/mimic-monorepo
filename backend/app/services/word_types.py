"""The word class (noun, verb, ...) of the words in a song, for colouring the lyrics.

Japanese words get their class from the tokenizer. For the other languages there is nothing
on the server that reads grammar, so each word is looked up in English Wiktionary, many words
per request, and the answer is kept for every song that uses the word. It reads the word, not
the sentence: a word that can be two things ("como") gets its most likely class.
"""

import asyncio
import logging
import re

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import WordType
from app.db.session import async_session_factory
from app.services.dictionary import korean_stems

logger = logging.getLogger(__name__)

WIKTIONARY_API = "https://en.wiktionary.org/w/api.php"
# The heading each language's entries stand under on English Wiktionary.
LANGUAGE_SECTIONS = {
    "es": ("Spanish",),
    "fr": ("French",),
    "it": ("Italian",),
    "pt": ("Portuguese",),
    "de": ("German",),
    "ru": ("Russian",),
    "uk": ("Ukrainian",),
    "ko": ("Korean",),
    "no": ("Norwegian Bokmål", "Norwegian", "Norwegian Nynorsk"),
    "ne": ("Nepali",),
    "nl": ("Dutch",),
    "pl": ("Polish",),
    "tr": ("Turkish",),
    "vi": ("Vietnamese",),
    "sv": ("Swedish",),
    "da": ("Danish",),
    "id": ("Indonesian",),
    "fi": ("Finnish",),
}
_CLASS_OF_HEADING = {
    "Noun": "noun",
    "Proper noun": "noun",
    "Verb": "verb",
    "Adjective": "adjective",
    # A participle ("нажатый", pressed) is a form of a verb.
    "Participle": "verb",
    "Adverb": "adverb",
    "Pronoun": "pronoun",
    "Preposition": "function",
    "Postposition": "function",
    "Conjunction": "function",
    "Article": "function",
    "Determiner": "function",
    "Particle": "function",
    "Contraction": "function",
}
# A word that can be one of these is one nearly every time it is sung ("de", "la", "mis").
_ALWAYS_LINKING = {"Preposition", "Postposition", "Article", "Determiner", "Contraction"}
_HEADING = re.compile(r"^={3,5}\s*([A-Za-z ]+?)\s*={3,5}\s*$", re.MULTILINE)

TITLES_PER_REQUEST = 40
MAX_WORDS_PER_SONG = 400
MAX_WORD_LENGTH = 48
REQUEST_SPACING_SECONDS = 2.0
REQUEST_TIMEOUT_SECONDS = 30.0
# Wiktionary answers 429 when asked too fast; wait this long and try the batch again.
RETRY_WAITS_SECONDS = (5.0, 20.0)

# Very common words whose Wiktionary page lists a rarer use first ("est" as "east").
_COMMON_WORDS = {
    "fr": {"à": "function", "est": "verb", "a": "verb", "suis": "verb", "sont": "verb", "été": "verb", "as": "verb", "es": "verb"},
    "es": {"a": "function", "es": "verb", "son": "verb", "era": "verb", "fue": "verb", "ha": "verb", "he": "verb"},
    "it": {"a": "function", "e": "function", "è": "verb", "sono": "verb", "era": "verb", "ha": "verb", "ho": "verb", "sei": "verb"},
    "pt": {"a": "function", "e": "function", "o": "function", "é": "verb", "são": "verb", "era": "verb", "foi": "verb", "tem": "verb"},
    "de": {"ist": "verb", "sind": "verb", "war": "verb", "bin": "verb", "hat": "verb", "habe": "verb"},
}


def _user_agent() -> str:
    """Wikimedia asks for an agent that says who is calling and where to find them."""
    settings = get_settings()
    home = (settings.public_api_url or "").rstrip("/")
    contact = settings.support_email or (f"{home}/privacy" if home else "language learning app")
    return f"MimicLyrics/1.0 ({contact})"

# One look-up job at a time for the whole server: Wiktionary limits how fast it is asked.
_lookup_lock = asyncio.Lock()
_songs_in_progress: set[str] = set()


def word_key(token: str) -> str:
    """A lyric word as it is keyed: lower-cased, without the punctuation around it."""
    start, end = 0, len(token)
    while start < end and not token[start].isalnum():
        start += 1
    while end > start and not token[end - 1].isalnum():
        end -= 1
    return token[start:end].lower()


def lyric_word_keys(lyrics_body: str) -> list[str]:
    """Every different word of the lyrics, in order of first appearance."""
    seen: dict[str, None] = {}
    for token in lyrics_body.split():
        key = word_key(token)
        if key and len(key) <= MAX_WORD_LENGTH and not key.isdigit():
            seen.setdefault(key, None)
    return list(seen)[:MAX_WORDS_PER_SONG]


def capitalised_inside_lines(lyrics_body: str) -> set[str]:
    """Words written with a capital somewhere other than the start of a line.

    In German that marks a noun, which Wiktionary files under the capitalised spelling
    ("Haus"); the lower-case page ("haus") is a different word.
    """
    found: set[str] = set()
    for line in lyrics_body.split("\n"):
        for token in line.split()[1:]:
            stripped = token.lstrip("\"'“„«(¡¿")
            if stripped[:1].isupper():
                key = word_key(token)
                if key:
                    found.add(key)
    return found


# Endings that give a word's class away when Wiktionary has no page for the form sung, which
# happens for many inflected Russian and Ukrainian words. Only clear, long endings are
# listed, longest first; a guess is better than a word left without colour.
_ENDINGS = {
    "ru": (
        ("verb", ("ться", "тся", "ешь", "ёшь", "ишь", "ете", "ёте", "ть")),
        ("adjective", ("ыми", "ими", "ого", "его", "ому", "ему", "ый", "ая", "яя", "ое", "ые", "ых", "ую", "юю")),
    ),
    "uk": (
        ("verb", ("тися", "ться", "ється", "єш", "еш", "иш", "ти")),
        ("adjective", ("ими", "ого", "ому", "ий", "их")),
    ),
}
MIN_GUESS_LENGTH = 5


def guess_by_ending(key: str, language: str) -> str | None:
    """The likely class of a word no dictionary page was found for, from how it ends."""
    if len(key) < MIN_GUESS_LENGTH:
        return None
    for kind, endings in _ENDINGS.get(language, ()):
        if key.endswith(endings):
            return kind
    return None


def lookup_titles(key: str, language: str, *, capital_first: bool = False) -> list[str]:
    """The Wiktionary page names to try for a lyric word, most likely first."""
    if language == "de" and capital_first:
        return [key.capitalize(), key]
    titles = [key]
    # "l'amour", "dell'anima": the word is what follows the apostrophe.
    for mark in ("'", "’"):
        if mark in key:
            tail = key.rsplit(mark, 1)[1]
            if len(tail) > 1:
                titles.append(tail)
    if language == "de":
        titles.append(key.capitalize())  # German nouns are filed with a capital
    if language == "ko":
        titles.extend(korean_stems(key)[:2])
    return list(dict.fromkeys(titles))


def parse_word_class(wikitext: str, language: str) -> str | None:
    """The word's class from its Wiktionary page, or None if the language has no entry there.

    A word that can be a preposition or an article is one nearly every time it is sung
    ("de", "la"), so that wins. A conjunction only wins when the page lists it first: "que"
    is a linking word, but "ya" is an adverb that can also join clauses. Then a pronoun;
    otherwise the first class the page lists.
    """
    for section in LANGUAGE_SECTIONS.get(language, ()):
        found = re.search(
            rf"^=={re.escape(section)}==\s*$(.*?)(?=^==[^=]|\Z)", wikitext, re.MULTILINE | re.DOTALL
        )
        if not found:
            continue
        headings = [heading for heading in _HEADING.findall(found.group(1)) if heading in _CLASS_OF_HEADING]
        if not headings:
            continue
        classes = [_CLASS_OF_HEADING[heading] for heading in headings]
        if classes[0] == "function" or _ALWAYS_LINKING.intersection(headings):
            return "function"
        if "pronoun" in classes:
            return "pronoun"
        return classes[0]
    return None


_JAPANESE_LETTER = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")
_DEFINITION = re.compile(r"^#(?![#:*])", re.MULTILINE)
# A word with this many meanings listed is no longer a plain look-up.
MANY_MEANINGS = 4


def parse_word_ease(wikitext: str, language: str) -> str | None:
    """How easy the word is to look up, from its Wiktionary page.

    "clear" when the page gives one word class and a few meanings, "several" when it gives
    more than one class or many meanings; None if the language has no entry on the page.
    """
    for section in LANGUAGE_SECTIONS.get(language, ()):
        found = re.search(
            rf"^=={re.escape(section)}==\s*$(.*?)(?=^==[^=]|\Z)", wikitext, re.MULTILINE | re.DOTALL
        )
        if not found:
            continue
        body = found.group(1)
        classes = {_CLASS_OF_HEADING[heading] for heading in _HEADING.findall(body) if heading in _CLASS_OF_HEADING}
        if not classes:
            continue
        meanings = len(_DEFINITION.findall(body))
        return "several" if len(classes) > 1 or meanings >= MANY_MEANINGS else "clear"
    return None


async def _fetch_pages(client: httpx.AsyncClient, titles: list[str]) -> dict[str, str]:
    """Page text by lower-cased title, for the pages that exist."""
    response = await client.get(
        WIKTIONARY_API,
        params={
            "action": "query",
            "prop": "revisions",
            "rvprop": "content",
            "rvslots": "main",
            "format": "json",
            "formatversion": "2",
            "titles": "|".join(titles),
        },
        headers={"User-Agent": _user_agent()},
    )
    response.raise_for_status()
    pages: dict[str, str] = {}
    for page in (response.json().get("query") or {}).get("pages") or []:
        revisions = page.get("revisions") or []
        if page.get("missing") or not revisions:
            continue
        content = ((revisions[0].get("slots") or {}).get("main") or {}).get("content")
        if content:
            pages[page["title"]] = content
    return pages


async def _fetch_all(all_titles: list[str]) -> tuple[dict[str, str], set[str]]:
    """Fetch the pages in batches: (text by title, the titles that were answered)."""
    pages: dict[str, str] = {}
    asked: set[str] = set()
    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
        for start in range(0, len(all_titles), TITLES_PER_REQUEST):
            batch = all_titles[start : start + TITLES_PER_REQUEST]
            for wait in (*RETRY_WAITS_SECONDS, None):
                try:
                    pages.update(await _fetch_pages(client, batch))
                    asked.update(batch)
                    break
                except httpx.HTTPStatusError as exc:
                    too_fast = exc.response.status_code == 429
                    logger.warning("Wiktionary answered %s for word classes", exc.response.status_code)
                    if not too_fast or wait is None:
                        break
                    await asyncio.sleep(wait)
                except (httpx.HTTPError, ValueError) as exc:
                    logger.warning("Wiktionary word class look-up failed: %r", exc)
                    break
            await asyncio.sleep(REQUEST_SPACING_SECONDS)
    return pages, asked


_JAPANESE_SECTION = re.compile(r"^==Japanese==\s*$(.*?)(?=^==[^=]|\Z)", re.MULTILINE | re.DOTALL)
# The single-character section of a page lists readings, not the meanings of a word.
_KANJI_SECTION = re.compile(r"^===Kanji===\s*$.*?(?=^===[^=]|\Z)", re.MULTILINE | re.DOTALL)
# A page written in kana often only points at the spellings the word really stands under.
_JAPANESE_SEE = re.compile(r"\{\{ja-see\|([^{}]*)\}\}")
# Lines that are not a meaning of the word itself: a family name, or a form of another word.
_JAPANESE_NOT_A_MEANING = re.compile(r"^#\s*\{\{(?:surname|ja-verb form of|inflection of)\b[^\n]*$", re.MULTILINE)
# Wiktionary lists rare and historical senses of Japanese words, so the bar is higher.
MANY_JAPANESE_MEANINGS = 6


def parse_japanese_ease(wikitext: str) -> tuple[str | None, list[str]]:
    """A Japanese word's rating from its Wiktionary page, and the pages it points at.

    "several" when the page lists many meanings or stands for several different words,
    "clear" when it lists a few. The rating is None when the page gives no meaning itself:
    with one page pointed at, that page holds the answer.
    """
    found = _JAPANESE_SECTION.search(wikitext)
    if not found:
        return None, []
    body = _KANJI_SECTION.sub("", found.group(1))
    targets = [
        part.strip()
        for group in _JAPANESE_SEE.findall(body)
        for part in group.split("|")
        if part.strip() and "=" not in part
    ]
    targets = list(dict.fromkeys(targets))
    meanings = len(_DEFINITION.findall(_JAPANESE_NOT_A_MEANING.sub("", body)))
    if len(targets) > 1 or meanings >= MANY_JAPANESE_MEANINGS or (meanings and targets):
        return "several", targets
    if meanings:
        return "clear", targets
    return None, targets


def japanese_word_keys(lyrics_body: str) -> list[str]:
    """The dictionary form of every different Japanese word of the lyrics, in order."""
    from app.services.lyric_tokens import tokenize_japanese_line

    seen: dict[str, None] = {}
    for line in lyrics_body.split("\n"):
        for token in tokenize_japanese_line(line.strip()):
            if token.tappable and _JAPANESE_LETTER.search(token.base):
                seen.setdefault(token.base[:96], None)
    return list(seen)


async def fetch_japanese_ease(keys: list[str]) -> dict[str, tuple[str | None, str]]:
    """Rate Japanese words (dictionary forms) on Wiktionary: (None, ease) by word.

    The word class is left empty: Japanese words get theirs when the line is split.
    A key is left out when its request failed.
    """
    pages, asked = await _fetch_all(keys)
    first = {key: parse_japanese_ease(pages[key]) for key in keys if key in pages}
    # する only points at 為る: the rating is on the page pointed at.
    follow = {key: targets[0] for key, (ease, targets) in first.items() if ease is None and len(targets) == 1}
    wanted = [title for title in dict.fromkeys(follow.values()) if title not in pages]
    if wanted:
        more, more_asked = await _fetch_all(wanted)
        pages.update(more)
        asked.update(more_asked)
    rated: dict[str, tuple[str | None, str]] = {}
    for key in keys:
        if key not in asked:
            continue
        ease = first[key][0] if key in first else None
        if ease is None and key in follow:
            if follow[key] not in asked:
                continue
            target = pages.get(follow[key])
            # The page pointed at has the meaning, whatever else it holds.
            ease = (parse_japanese_ease(target)[0] if target else None) or "clear"
        rated[key] = (None, ease or "unknown")
    return rated


async def fetch_word_classes(
    keys: list[str], language: str, *, capitalised: frozenset[str] = frozenset()
) -> dict[str, tuple[str | None, str]]:
    """Look the words up on Wiktionary: (class, ease) by word.

    A key is left out when its request failed.
    """
    titles_of = {key: lookup_titles(key, language, capital_first=key in capitalised) for key in keys}
    all_titles = list(dict.fromkeys(title for titles in titles_of.values() for title in titles))
    pages, asked = await _fetch_all(all_titles)

    classes: dict[str, tuple[str | None, str]] = {}
    for key, titles in titles_of.items():
        if not all(title in asked for title in titles):
            continue  # not answered: try again another time rather than store "unknown"
        kind = None
        ease = None
        for title in titles:
            # Wiktionary capitalises nothing itself, so a page is found under the title asked.
            text = pages.get(title)
            kind = parse_word_class(text, language) if text else None
            if kind:
                ease = parse_word_ease(text, language)
                break
        common = _COMMON_WORDS.get(language, {}).get(key)
        classes[key] = (
            common or kind or guess_by_ending(key, language),
            # A class guessed from the ending is still a word the dictionary does not know.
            ease or ("clear" if common else "unknown"),
        )
    return classes


async def known_word_classes(
    session: AsyncSession, language: str, keys: list[str]
) -> tuple[dict[str, str], list[str]]:
    """What is stored for these words: (class by word, words never looked up)."""
    if not keys:
        return {}, []
    rows = await session.execute(
        select(WordType.word, WordType.kind).where(WordType.language == language, WordType.word.in_(keys))
    )
    stored = dict(rows.all())
    known = {word: kind for word, kind in stored.items() if kind}
    return known, [key for key in keys if key not in stored]


async def stored_words(
    session: AsyncSession, language: str, keys: list[str]
) -> tuple[dict[str, str], dict[str, str], list[str]]:
    """What is stored for these words: (class by word, ease by word, words to look up).

    A word stored before words were rated is looked up once more to get its rating.
    """
    if not keys:
        return {}, {}, []
    rows = await session.execute(
        select(WordType.word, WordType.kind, WordType.ease).where(
            WordType.language == language, WordType.word.in_(keys)
        )
    )
    stored = {word: (kind, ease) for word, kind, ease in rows.all()}
    kinds = {word: kind for word, (kind, _) in stored.items() if kind}
    ease = {word: rating or "unknown" for word, (kind, rating) in stored.items() if rating or not kind}
    to_look_up = [key for key in keys if key not in stored or (stored[key][0] and not stored[key][1])]
    return kinds, ease, to_look_up


async def fill_word_classes_task(
    song_id: str, language: str, keys: list[str], capitalised: frozenset[str] = frozenset()
) -> None:
    """Look up and store the classes of words not seen before (runs after the request)."""
    if song_id in _songs_in_progress:
        return
    _songs_in_progress.add(song_id)
    try:
        async with _lookup_lock:
            if language == "ja":
                classes = await fetch_japanese_ease(keys)
            else:
                classes = await fetch_word_classes(keys, language, capitalised=capitalised)
            if not classes:
                return
            async with async_session_factory() as session:
                statement = insert(WordType).values(
                    [
                        {"language": language, "word": word[:96], "kind": kind, "ease": ease}
                        for word, (kind, ease) in classes.items()
                    ]
                )
                await session.execute(
                    statement.on_conflict_do_update(
                        index_elements=["language", "word"],
                        set_={"kind": statement.excluded.kind, "ease": statement.excluded.ease},
                    )
                )
                await session.commit()
            logger.info(
                "Stored word classes for %d %s words (%d known)",
                len(classes),
                language,
                sum(1 for kind, _ in classes.values() if kind),
            )
    except Exception:
        logger.exception("Storing word classes failed")
    finally:
        _songs_in_progress.discard(song_id)


def is_looking_up(song_id: str) -> bool:
    return song_id in _songs_in_progress
