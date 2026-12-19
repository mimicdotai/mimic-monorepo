import json
import logging
import re

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


class OpenAIError(Exception):
    def __init__(self, *, status_code: int, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(message)


def _headers() -> dict[str, str]:
    settings = get_settings()
    return {
        "Authorization": f"Bearer {settings.openai_compatible_key}",
        "Content-Type": "application/json",
    }


def _base_url() -> str:
    return get_settings().openai_compatible_url.rstrip("/")


async def generate_flashcard_content(
    *,
    selection_type: str,
    selected_text: str,
    context_line: str,
    language: str,
    track_name: str,
    artist_name: str,
    full_lyrics: str | None,
) -> dict:
    settings = get_settings()
    if not settings.openai_compatible_key:
        raise OpenAIError(status_code=503, message="OpenAI is not configured")

    system_prompt = (
        "You are a language-learning assistant. Return ONLY valid JSON with keys: "
        "front_word, reading, meaning, example_lyric, example_translation, notes. "
        "meaning and example_translation must be concise natural English. "
        "reading should use appropriate pronunciation notation for the target language "
        "(e.g. hiragana for Japanese). "
        "example_lyric should be the best example line from context, cleaned if needed."
    )
    user_prompt = {
        "selection_type": selection_type,
        "selected_text": selected_text,
        "context_line": context_line,
        "target_language_code": language,
        "track_name": track_name,
        "artist_name": artist_name,
        "full_lyrics_excerpt": (full_lyrics or "")[:4000],
    }

    payload = {
        "model": settings.model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(user_prompt, ensure_ascii=False)},
        ],
        "response_format": {"type": "json_object"},
    }

    timeout = settings.openai_request_timeout_seconds
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(
            f"{_base_url()}/chat/completions",
            headers=_headers(),
            json=payload,
        )

    if response.status_code in {408, 504}:
        raise OpenAIError(status_code=504, message="OpenAI request timed out")
    if response.status_code == 503:
        raise OpenAIError(status_code=503, message="OpenAI service unavailable")
    if response.is_error:
        raise OpenAIError(
            status_code=response.status_code,
            message=response.text[:500],
        )

    content = response.json()["choices"][0]["message"]["content"]
    data = json.loads(content)

    if selection_type == "verse":
        data.setdefault("front_word", selected_text.strip())

    data.setdefault("front_word", selected_text.strip())
    data.setdefault("example_lyric", context_line.strip())
    return data


async def generate_word_meaning(*, word: str, line: str, language: str) -> str | None:
    """A short English meaning of one word, for when no dictionary could be asked and the
    translator only spelled the word out. None when the model cannot say."""
    settings = get_settings()
    if not settings.openai_compatible_key:
        return None
    system_prompt = (
        "You are a bilingual dictionary for language learners. You get one word and the song "
        'line it was sung in. Return ONLY valid JSON of the form {"meaning": "<text>"}: the '
        "word's dictionary meaning in English, in at most six words, lower case, the sense that "
        "fits the line. Never answer with the word itself spelled in Latin letters. "
        'If you do not know the word, return {"meaning": ""}.'
    )
    payload = {
        "model": settings.model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": json.dumps({"word": word, "line": line, "language_code": language}, ensure_ascii=False),
            },
        ],
        "response_format": {"type": "json_object"},
    }
    try:
        async with httpx.AsyncClient(timeout=LINE_NOTE_TIMEOUT_SECONDS) as client:
            response = await client.post(f"{_base_url()}/chat/completions", headers=_headers(), json=payload)
        if response.is_error:
            logger.warning("Word meaning request failed (%s)", response.status_code)
            return None
        data = json.loads(response.json()["choices"][0]["message"]["content"])
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        logger.warning("Word meaning could not be made", exc_info=True)
        return None
    meaning = data.get("meaning") if isinstance(data, dict) else None
    if not isinstance(meaning, str):
        return None
    meaning = " ".join(meaning.split()).strip(" .")
    return meaning if meaning and len(meaning) <= 80 else None


LINE_NOTE_TIMEOUT_SECONDS = 12
MAX_LINE_NOTE_LENGTH = 200


async def generate_line_note(
    *,
    word: str,
    meaning: str,
    line: str,
    line_translation: str,
    language: str,
    track_name: str,
    artist_name: str,
) -> str | None:
    """What the word means in this lyric line, when the card's own meaning does not say it:
    slang, an idiom, a figure of speech, a play on words. None when the meaning is enough,
    and None when the model cannot be asked - the card is made either way."""
    settings = get_settings()
    if not settings.openai_compatible_key:
        return None

    system_prompt = (
        "You help a language learner with a flashcard made from a song lyric. You get one word, "
        "the dictionary meaning already on the card, and the lyric line it was sung in. "
        'Return ONLY valid JSON of the form {"note": "<text>"}. '
        "Write a note only when the dictionary meaning alone would leave the learner confused about "
        "this line: the word is slang, part of an idiom or set phrase, figurative, a play on words, "
        "or means something else here than the card says. The note is one short plain-English "
        "sentence, at most 25 words, saying what the word means in this line; name the whole "
        "expression when the word is part of one. "
        'The card shows the note after the label "In this line:", so do not begin with those words: '
        "begin with the word or the expression itself. Say what it does mean, not only that it is "
        "not literal. "
        "If the meaning on the card is only the word spelled in Latin letters, say what the word means. "
        'When the word simply means what the card says, return {"note": ""}. '
        "A note that only puts the line's translation in other words, or says the word means what "
        "the card says \"rather than just\" that, tells the learner nothing: return an empty note then. "
        "Never repeat the card's meaning, never translate the whole line, never quote more of the "
        "song than the line given, and do not guess: if you are not sure, return an empty note."
    )
    user_prompt = {
        "word": word,
        "meaning_on_card": meaning,
        "lyric_line": line,
        "line_translation": line_translation,
        "language_code": language,
        "track_name": track_name,
        "artist_name": artist_name,
    }
    payload = {
        "model": settings.model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(user_prompt, ensure_ascii=False)},
        ],
        "response_format": {"type": "json_object"},
    }
    try:
        async with httpx.AsyncClient(timeout=LINE_NOTE_TIMEOUT_SECONDS) as client:
            response = await client.post(f"{_base_url()}/chat/completions", headers=_headers(), json=payload)
        if response.is_error:
            logger.warning("Line note request failed (%s)", response.status_code)
            return None
        data = json.loads(response.json()["choices"][0]["message"]["content"])
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        logger.warning("Line note could not be made", exc_info=True)
        return None
    note = data.get("note") if isinstance(data, dict) else None
    if not isinstance(note, str):
        return None
    note = clean_line_note(note)
    if not note or len(note) > MAX_LINE_NOTE_LENGTH:
        return None
    return note


_NOTE_OPENING = re.compile(r"^(?:note\s*:\s*)?in this line\s*[,:]?\s*", re.IGNORECASE)


def clean_line_note(note: str) -> str:
    """The note as it goes on the card, which already labels it "In this line"."""
    note = _NOTE_OPENING.sub("", " ".join(note.split()))
    return note[:1].upper() + note[1:]


def _meaning_from_content(content: object) -> str:
    """Pull the meaning out of a model reply, whether or not it kept to the JSON format."""
    if not isinstance(content, str):
        return ""
    text = content.strip()
    # Some providers wrap JSON in a Markdown code fence.
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text[:4].lower() == "json":
            text = text[4:].strip()
    try:
        data = json.loads(text)
    except ValueError:
        return text
    if isinstance(data, dict):
        return str(data.get("meaning") or "").strip()
    return text


async def generate_track_meaning_text(
    *,
    track_name: str,
    artist_name: str,
    lyrics_body: str,
    lyrics_language: str | None,
    target_language: str,
) -> str:
    settings = get_settings()
    if not settings.openai_compatible_key:
        raise OpenAIError(status_code=503, message="OpenAI is not configured")

    system_prompt = (
        "You are a language-learning assistant. Return ONLY valid JSON with one key: "
        '"meaning". The meaning must be a concise English explanation (2-4 short paragraphs) '
        "of what the song is about: themes, mood, narrative, and cultural context where helpful. "
        "Write for a learner studying the target language. Do not quote the full lyrics."
    )
    user_prompt = {
        "track_name": track_name,
        "artist_name": artist_name,
        "target_language_code": target_language,
        "lyrics_language": lyrics_language,
        "lyrics_excerpt": lyrics_body[:6000],
    }

    payload = {
        "model": settings.model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(user_prompt, ensure_ascii=False)},
        ],
        "response_format": {"type": "json_object"},
    }

    timeout = settings.openai_request_timeout_seconds
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{_base_url()}/chat/completions",
                headers=_headers(),
                json=payload,
            )
    except httpx.TimeoutException as exc:
        raise OpenAIError(status_code=504, message="The AI service timed out") from exc
    except httpx.HTTPError as exc:
        raise OpenAIError(status_code=502, message="The AI service could not be reached") from exc

    if response.status_code in {408, 504}:
        raise OpenAIError(status_code=504, message="The AI service timed out")
    if response.is_error:
        # Never pass the provider's own status on: a 401 from it would sign the app user out.
        logger.error("AI meaning request failed (%s): %s", response.status_code, response.text[:500])
        reason = "is out of free quota or rate limited" if response.status_code == 429 else "rejected the request"
        raise OpenAIError(status_code=502, message=f"The AI service {reason}")

    try:
        content = response.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise OpenAIError(status_code=502, message="The AI service returned an unreadable answer") from exc

    meaning = _meaning_from_content(content)
    if not meaning:
        raise OpenAIError(status_code=502, message="The AI service returned an empty meaning")
    return meaning


async def synthesize_speech(text: str) -> bytes:
    settings = get_settings()
    if not settings.openai_compatible_key:
        raise OpenAIError(status_code=503, message="OpenAI is not configured")
    if not text.strip():
        return b""

    payload = {
        "model": settings.openai_tts_model,
        "input": text.strip(),
        "voice": settings.openai_tts_voice,
        "response_format": "mp3",
    }

    timeout = settings.openai_request_timeout_seconds
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(
            f"{_base_url()}/audio/speech",
            headers=_headers(),
            json=payload,
        )

    if response.status_code in {408, 504}:
        raise OpenAIError(status_code=504, message="OpenAI TTS timed out")
    if response.status_code == 503:
        raise OpenAIError(status_code=503, message="OpenAI TTS unavailable")
    if response.is_error:
        raise OpenAIError(
            status_code=response.status_code,
            message=response.text[:500],
        )

    return response.content


async def generate_lyric_line_translations(
    *,
    track_name: str,
    artist_name: str,
    lyrics_language: str | None,
    lines: list[dict],
) -> dict[str, str]:
    """Translate lyric lines to English. ``lines`` is [{"id": "1", "text": "..."}]; returns {id: English}."""
    settings = get_settings()
    if not settings.openai_compatible_key:
        raise OpenAIError(status_code=503, message="OpenAI is not configured")

    system_prompt = (
        "You translate song lyrics into English for language learners. "
        'Return ONLY valid JSON of the form {"translations": {"<id>": "<English translation>"}} '
        "with exactly one entry for every input line id. Rules: translate each line on its own; "
        "never merge, split, reorder or skip lines; write natural English that stays close to the "
        "original wording so a learner can match the two; keep explicit language as it is; "
        "a line that is already English, or is only vocal sounds such as 'la la la', is returned unchanged; "
        "do not add romanisation, notes, quotation marks or explanations; "
        "the lines may be an excerpt of the song, so do not continue or complete them."
    )
    user_prompt = {
        "track_name": track_name,
        "artist_name": artist_name,
        "lyrics_language": lyrics_language,
        "lines": lines,
    }
    payload = {
        "model": settings.model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(user_prompt, ensure_ascii=False)},
        ],
        "response_format": {"type": "json_object"},
    }

    timeout = settings.openai_request_timeout_seconds
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{_base_url()}/chat/completions",
                headers=_headers(),
                json=payload,
            )
    except httpx.TimeoutException as exc:
        raise OpenAIError(status_code=504, message="OpenAI request timed out") from exc
    except httpx.HTTPError as exc:
        raise OpenAIError(status_code=502, message="OpenAI request failed") from exc

    if response.status_code in {408, 504}:
        raise OpenAIError(status_code=504, message="OpenAI request timed out")
    if response.is_error:
        # Never pass the provider's own status on: a 401 from it would sign the app user out.
        logger.error("OpenAI translation request failed (%s): %s", response.status_code, response.text[:500])
        raise OpenAIError(status_code=502, message="OpenAI request failed")

    try:
        choice = response.json()["choices"][0]
        data = json.loads(choice["message"]["content"])
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise OpenAIError(status_code=502, message="OpenAI returned an unreadable translation") from exc

    translations = data.get("translations") if isinstance(data, dict) else None
    if not isinstance(translations, dict):
        raise OpenAIError(status_code=502, message="OpenAI returned an unreadable translation")
    return {str(key): value for key, value in translations.items() if isinstance(value, str)}


async def generate_song_tags(
    *,
    songs: list[dict],
    allowed_tags: list[str],
    language_name: str,
) -> dict[str, list[str]]:
    """Say what kind of song each one is. ``songs`` is [{"id", "title", "artist"}]; returns {id: [tags]}."""
    settings = get_settings()
    if not settings.openai_compatible_key:
        raise OpenAIError(status_code=503, message="OpenAI is not configured")

    system_prompt = (
        f"You label {language_name}-language songs for a music app. For every song pick the tags, "
        "from the allowed list only, that clearly describe it: its style, mood and era "
        "(by first release). 'Popular' means widely known hits; 'Classics' means long-loved songs; "
        "'Clear vocals' and 'Easy to sing along' mean the words are sung clearly and at an easy pace. "
        "Use only what you know about the song; a song you do not recognise gets an empty list. "
        'Return ONLY valid JSON of the form {"tags": {"<id>": ["<tag>", ...]}} with one entry per song id.'
    )
    payload = {
        "model": settings.model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": json.dumps({"allowed_tags": allowed_tags, "songs": songs}, ensure_ascii=False),
            },
        ],
        "response_format": {"type": "json_object"},
    }
    try:
        async with httpx.AsyncClient(timeout=settings.openai_request_timeout_seconds) as client:
            response = await client.post(f"{_base_url()}/chat/completions", headers=_headers(), json=payload)
    except httpx.TimeoutException as exc:
        raise OpenAIError(status_code=504, message="OpenAI request timed out") from exc
    except httpx.HTTPError as exc:
        raise OpenAIError(status_code=502, message="OpenAI request failed") from exc
    if response.is_error:
        logger.error("OpenAI tag request failed (%s): %s", response.status_code, response.text[:500])
        raise OpenAIError(status_code=502, message="OpenAI request failed")
    try:
        data = json.loads(response.json()["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise OpenAIError(status_code=502, message="OpenAI returned unreadable tags") from exc
    tags = data.get("tags") if isinstance(data, dict) else None
    if not isinstance(tags, dict):
        raise OpenAIError(status_code=502, message="OpenAI returned unreadable tags")
    return {
        str(key): [tag for tag in value if isinstance(tag, str)]
        for key, value in tags.items()
        if isinstance(value, list)
    }


WORD_ENTRY_TIMEOUT_SECONDS = 25
_ENTRY_RULES = (
    "For each word give its dictionary form and its meaning in English. "
    "\"base\" is the dictionary form in the word's own script: the infinitive or citation form of "
    "a conjugated verb or adjective (Korean 있어 -> 있다, 자라고 -> 자라다), the noun without "
    "particles or case endings; the word itself when it already is one. "
    "\"meaning\" is the dictionary meaning of that base form, lower case, at most six words, "
    "verbs as \"to ...\" (있다 -> \"to be, to exist, to have\"). Give the meaning of the word, "
    "never a description of its grammar, and never the word spelled in Latin letters. "
    "Leave both empty for a word you do not know: do not guess."
)


WORD_KINDS = frozenset({"noun", "verb", "adjective", "adverb", "pronoun", "function"})


def _clean_entry(item: object) -> dict[str, str] | None:
    if not isinstance(item, dict):
        return None
    meaning = item.get("meaning")
    if not isinstance(meaning, str):
        return None
    meaning = " ".join(meaning.split()).strip(" .")
    if not meaning or len(meaning) > 80:
        return None
    base = item.get("base")
    base = " ".join(base.split()) if isinstance(base, str) else ""
    kind = item.get("kind")
    kind = kind.strip().lower() if isinstance(kind, str) else ""
    return {"base": base, "meaning": meaning, "kind": kind if kind in WORD_KINDS else ""}


async def _ask_json(system_prompt: str, user_prompt: dict, what: str) -> dict | None:
    settings = get_settings()
    if not settings.openai_compatible_key:
        return None
    payload = {
        "model": settings.model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(user_prompt, ensure_ascii=False)},
        ],
        "response_format": {"type": "json_object"},
    }
    try:
        async with httpx.AsyncClient(timeout=WORD_ENTRY_TIMEOUT_SECONDS) as client:
            response = await client.post(f"{_base_url()}/chat/completions", headers=_headers(), json=payload)
        if response.is_error:
            logger.warning("%s request failed (%s)", what, response.status_code)
            return None
        data = json.loads(response.json()["choices"][0]["message"]["content"])
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        logger.warning("%s could not be made", what, exc_info=True)
        return None
    return data if isinstance(data, dict) else None


async def generate_word_entry(
    *,
    word: str,
    line: str,
    line_translation: str,
    language: str,
    dictionary: str | None,
) -> dict[str, str] | None:
    """The dictionary form and meaning of a word sung in a line, for when the dictionary has no
    entry, only points at another form, or disagrees with the line. None when the model
    cannot say."""
    system_prompt = (
        "You are a bilingual dictionary for language learners. You get one word, the song line "
        "it was sung in, that line in English, and what a free dictionary says about the word "
        "(which may be missing, about another word that is spelled alike, or only a pointer to "
        'another form). Return ONLY valid JSON of the form {"base": "<text>", "meaning": "<text>"}. '
        + _ENTRY_RULES
        + " Choose the sense that fits the line."
    )
    data = await _ask_json(
        system_prompt,
        {
            "word": word,
            "lyric_line": line,
            "line_translation": line_translation,
            "language_code": language,
            "dictionary_says": dictionary or "",
        },
        "Word entry",
    )
    return _clean_entry(data)


async def generate_word_entries(words: list[str], language: str) -> dict[str, dict[str, str]]:
    """Dictionary form and meaning for several words at once, for the dictionary list. Words the
    model does not know are left out."""
    if not words:
        return {}
    system_prompt = (
        "You are a bilingual dictionary for language learners. You get a list of words from song "
        'lyrics in one language. Return ONLY valid JSON of the form {"entries": [{"word": '
        '"<the word as given>", "base": "<text>", "meaning": "<text>", "kind": "<class>"}]}, one entry '
        "per word, in the same order. " + _ENTRY_RULES + " Give the most common everyday sense. "
        '"kind" is the word class, one of: noun, verb, adjective, adverb, pronoun, function '
        "(function = articles, prepositions, conjunctions, particles, interjections)."
    )
    data = await _ask_json(system_prompt, {"language_code": language, "words": words}, "Word entries")
    entries = data.get("entries") if data else None
    if not isinstance(entries, list):
        return {}
    wanted = set(words)
    found: dict[str, dict[str, str]] = {}
    for item in entries:
        word = item.get("word") if isinstance(item, dict) else None
        cleaned = _clean_entry(item)
        if isinstance(word, str) and word in wanted and cleaned is not None:
            found[word] = cleaned
    return found
