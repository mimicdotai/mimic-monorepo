from pydantic import BaseModel


class SupportedLanguage(BaseModel):
    name: str
    code: str
    flag_url: str


# ISO 639-1 codes, the same codes lyrics language detection stores in track_lyrics.lyrics_language.
SUPPORTED_LANGUAGE_CODES = frozenset({"ja", "it", "fr", "ne", "no"})

SUPPORTED_LANGUAGES: list[SupportedLanguage] = [
    SupportedLanguage(
        name="Japanese",
        code="ja",
        flag_url="https://flagcdn.com/w40/jp.png",
    ),
    SupportedLanguage(
        name="Italian",
        code="it",
        flag_url="https://flagcdn.com/w40/it.png",
    ),
    SupportedLanguage(
        name="French",
        code="fr",
        flag_url="https://flagcdn.com/w40/fr.png",
    ),
    SupportedLanguage(
        name="Nepali",
        code="ne",
        flag_url="https://flagcdn.com/w40/np.png",
    ),
    SupportedLanguage(
        name="Norwegian",
        code="no",
        flag_url="https://flagcdn.com/w40/no.png",
    ),
]


def validate_language_code(language: str) -> str:
    normalized = language.strip().lower()
    if normalized not in SUPPORTED_LANGUAGE_CODES:
        allowed = ", ".join(sorted(SUPPORTED_LANGUAGE_CODES))
        raise ValueError(f"Unsupported language code '{language}'. Supported: {allowed}")
    return normalized
