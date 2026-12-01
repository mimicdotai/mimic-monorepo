"""Word look-ups from free dictionaries, used to fill flashcards without an AI model.

Japanese uses Jisho (it also resolves conjugated forms to the dictionary form); the other
languages use English Wiktionary. Both are best-effort: any failure returns None and the card is
left for the user to complete.
"""

import html
import logging
import re
from dataclasses import dataclass
from urllib.parse import quote

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

JISHO_SEARCH_URL = "https://jisho.org/api/v1/search/words"
WIKTIONARY_DEFINITION_URL = "https://en.wiktionary.org/api/rest_v1/page/definition/{word}"
# Wiktionary files Norwegian under Bokmål, plain Norwegian and Nynorsk.
WIKTIONARY_LANGUAGE_KEYS = {"fr": ("fr",), "it": ("it",), "no": ("nb", "no", "nn"), "ne": ("ne",), "ja": ("ja",)}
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


_cache: dict[tuple[str, str], WordEntry | None] = {}


def _headers() -> dict[str, str]:
    return {"User-Agent": get_settings().lrclib_user_agent}


def _plain(text: str) -> str:
    return _SPACES.sub(" ", html.unescape(_TAG.sub("", text))).strip()


def parse_jisho(payload: object) -> WordEntry | None:
    entries = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(entries, list) or not entries:
        return None
    entry = entries[0]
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
    return parse_jisho(response.json())


async def _lookup_wiktionary(client: httpx.AsyncClient, word: str, language: str) -> WordEntry | None:
    candidates = [word] if word == word.lower() else [word, word.lower()]
    for candidate in candidates:
        url = WIKTIONARY_DEFINITION_URL.format(word=quote(candidate, safe=""))
        response = await client.get(url, headers=_headers())
        if response.status_code == 404:
            continue
        if response.is_error:
            return None
        entry = parse_wiktionary(response.json(), language)
        if entry is not None:
            return entry
    return None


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
            if language == "ja":
                entry = await _lookup_japanese(client, cleaned)
            else:
                entry = await _lookup_wiktionary(client, cleaned, language)
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Dictionary look-up failed (%s): %r", language, exc)
        return None  # not cached: the service may be back in a moment

    if len(_cache) >= MAX_CACHE_ENTRIES:
        _cache.clear()
    _cache[key] = entry
    return entry
