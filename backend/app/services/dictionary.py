"""Word look-ups from free dictionaries, used to fill flashcards without an AI model.

Japanese uses Jisho (it also resolves conjugated forms to the dictionary form); the other
languages use English Wiktionary. Both are best-effort: any failure returns None and the card is
left for the user to complete.
"""

import html
import logging
import re
from dataclasses import dataclass, replace
from urllib.parse import quote

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

JISHO_SEARCH_URL = "https://jisho.org/api/v1/search/words"
WIKTIONARY_DEFINITION_URL = "https://en.wiktionary.org/api/rest_v1/page/definition/{word}"
# Wiktionary files Norwegian under Bokmål, plain Norwegian and Nynorsk.
WIKTIONARY_LANGUAGE_KEYS = {
    "fr": ("fr",),
    "it": ("it",),
    "no": ("nb", "no", "nn"),
    "ne": ("ne",),
    "ja": ("ja",),
    "es": ("es",),
    "pt": ("pt",),
    "de": ("de",),
    "ru": ("ru",),
    "uk": ("uk",),
    "ko": ("ko",),
    "nl": ("nl",),
    "pl": ("pl",),
    "tr": ("tr",),
    "vi": ("vi",),
    "sv": ("sv",),
    "da": ("da",),
    "id": ("id",),
    "fi": ("fi",),
    "zh": ("zh",),
}
# Korean writes particles onto the end of a word (사랑 + 을). When the word as written has no
# entry, it is tried again without one of these endings, longest first.
KOREAN_PARTICLES = (
    "에서는", "에게서", "으로는", "이라고", "에서", "에게", "한테", "으로", "이랑", "처럼", "까지", "부터", "보다",
    "마다", "라고", "하고", "은", "는", "이", "가", "을", "를", "의", "에", "도", "로", "와", "과", "만", "랑", "야",
)


def korean_stems(word: str) -> list[str]:
    """The word with one trailing particle removed, for each particle it could end in."""
    return [word[: -len(ending)] for ending in KOREAN_PARTICLES if word.endswith(ending) and len(word) > len(ending)]
REQUEST_TIMEOUT_SECONDS = 8.0
MAX_MEANINGS = 3
MAX_GLOSSES = 30
MAX_CACHE_ENTRIES = 5000

_TAG = re.compile(r"<[^>]+>")
_SPACES = re.compile(r"\s+")
_EDGE_PUNCTUATION = " \t\n.,;:!?¡¿\"'“”‘’«»()[]{}…—–-、。！？「」『』・"


@dataclass(frozen=True)
class WordEntry:
    meaning: str
    reading: str | None = None
    dictionary_form: str | None = None
    source: str = ""
    # Every meaning found, for matching against a translation (``meaning`` is the short form).
    glosses: tuple[str, ...] = ()
    # Other words written or read exactly the same (そば is buckwheat 蕎麦, and "beside" 側).
    # The line a word is sung in says which one it is.
    alternatives: tuple["WordEntry", ...] = ()

    @property
    def first_sense(self) -> str:
        """Only the first, most common sense: short enough to learn from a card."""
        return first_sense(self.meaning)


_REMARK = re.compile(r"\s*\(([^()]*)\)")
_LATIN_NAME = re.compile(r"[A-Z][a-z]+ [a-z]+(?: (?:var\. |subsp\. )?[a-z]+)?")


def without_usage_remarks(sense: str) -> str:
    """A sense without its long bracketed usage remark: "to be (followed by substantives only)"
    -> "to be". Short brackets that tell senses apart ("bank (of a river)") stay."""
    def dropped(found: re.Match) -> str:
        remark = found.group(1)
        # Long remarks go, and so does a plant's or animal's Latin name ("Fagopyrum esculentum").
        return "" if len(remark.split()) > 3 or _LATIN_NAME.fullmatch(remark) else found.group(0)

    trimmed = _REMARK.sub(dropped, sense)
    # Jisho writes a gap to fill as "...": "appearing ..., looking ..." reads better without.
    trimmed = re.sub(r"\s*(\.\.\.|…)", "", trimmed)
    trimmed = " ".join(trimmed.split()).strip(" ,;")
    return trimmed or sense


def all_senses(meaning: str) -> str:
    """Every sense of an entry, each tidied the way a card's first sense is."""
    return "; ".join(without_usage_remarks(sense) for sense in meaning.split("; ") if sense.strip())


def first_sense(meaning: str) -> str:
    """Senses are joined with "; " - keep the first ("to go, to move; to proceed" -> "to go, to move")."""
    first = meaning.split("; ", 1)[0].strip() or meaning.strip()
    return without_usage_remarks(first)


_cache: dict[tuple[str, str], WordEntry | None] = {}


def _headers() -> dict[str, str]:
    return {"User-Agent": get_settings().lrclib_user_agent}


def _plain(text: str) -> str:
    return _SPACES.sub(" ", html.unescape(_TAG.sub("", text))).strip()


MAX_ALTERNATIVES = 4


def _jisho_entry(entry: object) -> WordEntry | None:
    if not isinstance(entry, dict):
        return None
    forms = entry.get("japanese") or [{}]
    form = forms[0] if isinstance(forms[0], dict) else {}
    meanings: list[str] = []
    glosses: list[str] = []
    for sense in entry.get("senses") or []:
        definitions = sense.get("english_definitions") if isinstance(sense, dict) else None
        if not definitions:
            continue
        glosses.extend(str(item) for item in definitions)
        if len(meanings) < MAX_MEANINGS:
            meanings.append(", ".join(str(item) for item in definitions[:3]))
    if not meanings:
        return None
    return WordEntry(
        glosses=tuple(glosses[:MAX_GLOSSES]),
        meaning="; ".join(meanings),
        reading=form.get("reading") or None,
        dictionary_form=form.get("word") or form.get("reading") or None,
        source="Jisho",
    )


def _is_written_as(entry: object, word: str) -> bool:
    """Whether the entry is this very word: one of its spellings or readings is the word."""
    if not isinstance(entry, dict):
        return False
    return any(
        isinstance(form, dict) and word in (form.get("word"), form.get("reading"))
        for form in entry.get("japanese") or []
    )


def parse_jisho(payload: object, word: str | None = None) -> WordEntry | None:
    """The first entry found. With ``word``, the other entries written or read exactly like it
    are kept as alternatives."""
    entries = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(entries, list) or not entries:
        return None
    main = _jisho_entry(entries[0])
    if main is None or not word:
        return main
    others = [
        other
        for entry in entries[1:]
        if _is_written_as(entry, word) and (other := _jisho_entry(entry)) is not None
    ]
    return replace(main, alternatives=tuple(others[:MAX_ALTERNATIVES])) if others else main


def entry_for_line(entry: WordEntry | None, said: str | None, translation: str | None) -> WordEntry | None:
    """The word that was sung, where the dictionary has several written the same.

    The first entry stays unless the translated line agrees with another one and not with it:
    first going by the word's own place in the translation, then by the whole line.
    """
    from app.services.word_match import find_translation_matches

    if entry is None or not entry.alternatives:
        return entry
    for evidence in (said, translation):
        if not evidence:
            continue
        if find_translation_matches(evidence, [entry.meaning, *entry.glosses]):
            return entry
        for other in entry.alternatives:
            if find_translation_matches(evidence, [other.meaning, *other.glosses]):
                return other
    return entry


def parse_wiktionary(payload: object, language: str) -> WordEntry | None:
    if not isinstance(payload, dict):
        return None
    for key in WIKTIONARY_LANGUAGE_KEYS.get(language, (language,)):
        meanings: list[str] = []
        for entry in payload.get(key) or []:
            for definition in (entry.get("definitions") or []) if isinstance(entry, dict) else []:
                text = _plain(str(definition.get("definition") or "")) if isinstance(definition, dict) else ""
                if text and text not in meanings:
                    meanings.append(text)
                if len(meanings) >= MAX_MEANINGS:
                    break
            if len(meanings) >= MAX_MEANINGS:
                break
        if meanings:
            return WordEntry(meaning="; ".join(meanings), source="Wiktionary", glosses=tuple(meanings))
    return None


async def _lookup_japanese(client: httpx.AsyncClient, word: str) -> WordEntry | None:
    response = await client.get(JISHO_SEARCH_URL, params={"keyword": word}, headers=_headers())
    if response.is_error:
        return None
    return parse_jisho(response.json(), word)


async def _lookup_wiktionary(client: httpx.AsyncClient, word: str, language: str) -> WordEntry | None:
    candidates = [word] if word == word.lower() else [word, word.lower()]
    if language == "ko":
        candidates += korean_stems(word)[:3]
    elif language == "de" and word[:1].islower():
        candidates.append(word.capitalize())  # German nouns are filed with a capital
    for candidate in candidates:
        url = WIKTIONARY_DEFINITION_URL.format(word=quote(candidate, safe=""))
        response = await client.get(url, headers=_headers())
        if response.status_code == 404:
            continue
        # "Too many requests" is no answer: raised, so it is not remembered as "no such word".
        response.raise_for_status()
        entry = parse_wiktionary(response.json(), language)
        if entry is not None:
            return entry
    return None


async def lookup_entry(client: httpx.AsyncClient, word: str, language: str) -> WordEntry | None:
    """The entry for a word, asked of its dictionary now: nothing is remembered, and a failed
    request is raised. ``lookup_word`` is this with a memory and without the errors."""
    if language == "zh":
        from app.services.chinese import lookup_chinese  # a local dictionary, no request made

        return lookup_chinese(word)
    if language == "ja":
        return await _lookup_japanese(client, word)
    return await _lookup_wiktionary(client, word, language)


async def lookup_word(word: str, language: str) -> WordEntry | None:
    """Dictionary entry for a single word, or None when nothing was found or the service failed."""
    cleaned = word.strip().strip(_EDGE_PUNCTUATION)
    if not cleaned:
        return None
    key = (language, cleaned)
    if key in _cache:
        return _cache[key]

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            entry = await lookup_entry(client, cleaned, language)
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Dictionary look-up failed (%s): %r", language, exc)
        return None  # not cached: the service may be back in a moment

    if len(_cache) >= MAX_CACHE_ENTRIES:
        _cache.clear()
    _cache[key] = entry
    return entry
