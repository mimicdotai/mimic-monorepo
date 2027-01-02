"""Machine translation of lyric lines to English without an AI chat model.

Uses DeepL when DEEPL_API_KEY is set (free tier: sign-up needed, generous monthly allowance,
no Nepali), otherwise MyMemory, which needs no account but has a small daily allowance per
caller. Everything here is best-effort: a line that could not be translated comes back as None.
"""

import logging

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

TARGET_LANGUAGE = "en"
DEEPL_SOURCE_LANGUAGES = {
    "ja": "JA",
    "it": "IT",
    "fr": "FR",
    "no": "NB",
    "es": "ES",
    "pt": "PT",
    "de": "DE",
    "ru": "RU",
    "uk": "UK",
    "ko": "KO",
    "nl": "NL",
    "pl": "PL",
    "tr": "TR",
    "vi": "VI",
    "sv": "SV",
    "da": "DA",
    "id": "ID",
    "fi": "FI",
    "zh": "ZH",
}
MYMEMORY_SOURCE_LANGUAGES = {
    code: code
    for code in (
        "ja", "it", "fr", "no", "ne", "es", "pt", "de", "ru", "uk", "ko",
        "nl", "pl", "tr", "vi", "sv", "da", "id", "fi",
    )
}
MYMEMORY_SOURCE_LANGUAGES["zh"] = "zh-CN"
MYMEMORY_URL = "https://api.mymemory.translated.net/get"
MYMEMORY_MAX_CHARS = 480  # the service rejects longer queries
DEEPL_BATCH_SIZE = 50
REQUEST_TIMEOUT_SECONDS = 15.0


def translation_provider_name(source_language: str | None) -> str:
    """Which service would translate from this language: "deepl" or "mymemory"."""
    if get_settings().deepl_api_key and (source_language or "") in DEEPL_SOURCE_LANGUAGES:
        return "deepl"
    return "mymemory"


async def _translate_deepl(
    client: httpx.AsyncClient,
    texts: list[str],
    source_language: str,
    context: str | None = None,
) -> list[str | None]:
    settings = get_settings()
    results: list[str | None] = []
    for start in range(0, len(texts), DEEPL_BATCH_SIZE):
        batch = texts[start : start + DEEPL_BATCH_SIZE]
        response = await client.post(
            f"{settings.deepl_api_url.rstrip('/')}/v2/translate",
            headers={"Authorization": f"DeepL-Auth-Key {settings.deepl_api_key}"},
            json={
                "text": batch,
                "source_lang": DEEPL_SOURCE_LANGUAGES[source_language],
                "target_lang": "EN-US",
                # Surrounding text that guides the translation but is not itself translated.
                **({"context": context} if context else {}),
            },
        )
        if response.is_error:
            logger.warning("DeepL answered %s", response.status_code)
            results.extend([None] * len(batch))
            continue
        translations = response.json().get("translations") or []
        for index in range(len(batch)):
            item = translations[index] if index < len(translations) else None
            text = item.get("text") if isinstance(item, dict) else None
            results.append(text.strip() if isinstance(text, str) and text.strip() else None)
    return results


async def _translate_mymemory(
    client: httpx.AsyncClient,
    texts: list[str],
    source_language: str | None,
) -> list[str | None]:
    settings = get_settings()
    source = MYMEMORY_SOURCE_LANGUAGES.get(source_language or "", "autodetect")
    results: list[str | None] = []
    out_of_quota = False

    for text in texts:
        if out_of_quota or len(text) > MYMEMORY_MAX_CHARS:
            results.append(None)
            continue
        params = {"q": text, "langpair": f"{source}|{TARGET_LANGUAGE}"}
        if settings.mymemory_email:
            params["de"] = settings.mymemory_email  # raises the daily allowance
        response = await client.get(MYMEMORY_URL, params=params)
        payload = response.json() if not response.is_error or response.status_code == 429 else {}
        translated = (payload.get("responseData") or {}).get("translatedText")
        status = str(payload.get("responseStatus", response.status_code))
        if status == "429" or (isinstance(translated, str) and translated.upper().startswith("MYMEMORY WARNING")):
            logger.warning("MyMemory daily allowance is used up")
            out_of_quota = True
            results.append(None)
            continue
        if status != "200" or not isinstance(translated, str) or not translated.strip():
            results.append(None)
            continue
        results.append(translated.strip())
    return results


async def translate_texts(
    texts: list[str],
    source_language: str | None,
    *,
    context: str | None = None,
) -> list[str | None]:
    """Translate each text to English. The result has one entry per input, None where it failed.

    ``context`` is surrounding text that helps choose the right sense (used by DeepL only).
    """
    if not texts:
        return []
    if not get_settings().lyrics_may_be_translated:
        return [None] * len(texts)  # lyrics and their words are not sent to a translator
    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            if translation_provider_name(source_language) == "deepl":
                translated = await _translate_deepl(client, texts, source_language or "", context)
                if any(item is not None for item in translated):
                    return translated
                # DeepL gave nothing at all (a language it refuses, or it is down): try the other service.
            return await _translate_mymemory(client, texts, source_language)
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Translation request failed: %r", exc)
        return [None] * len(texts)


async def translate_text(text: str, source_language: str | None) -> str | None:
    return (await translate_texts([text], source_language))[0]


async def translate_word(word: str, source_language: str | None, *, context: str | None = None) -> str | None:
    """Translate one word, using the line it came from to pick the sense.

    A lone word often comes back unchanged ("soldo" -> "soldo"); that is not a translation, so
    it is reported as None.
    """
    translated = (await translate_texts([word], source_language, context=context))[0]
    if translated is None or translated.strip().casefold() == word.strip().casefold():
        return None
    return translated
