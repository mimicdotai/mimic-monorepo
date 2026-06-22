import json
import logging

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
    meaning = str(data.get("meaning") or "").strip()
    if not meaning:
        raise OpenAIError(status_code=503, message="OpenAI returned empty track meaning")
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
