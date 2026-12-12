from pydantic import BaseModel


class SupportedLanguage(BaseModel):
    name: str
    code: str
    flag_url: str


# ISO 639-1 codes, the same codes lyrics language detection stores in track_lyrics.lyrics_language.
SUPPORTED_LANGUAGE_CODES = frozenset(
    {"ja", "it", "fr", "ne", "no", "es", "pt", "de", "ru", "uk", "ko",
     "nl", "pl", "tr", "vi", "sv", "da", "id", "fi", "zh"}
)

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
    SupportedLanguage(
        name="Spanish",
        code="es",
        flag_url="https://flagcdn.com/w40/es.png",
    ),
    SupportedLanguage(
        name="Portuguese",
        code="pt",
        flag_url="https://flagcdn.com/w40/pt.png",
    ),
    SupportedLanguage(
        name="German",
        code="de",
        flag_url="https://flagcdn.com/w40/de.png",
    ),
    SupportedLanguage(
        name="Russian",
        code="ru",
        flag_url="https://flagcdn.com/w40/ru.png",
    ),
    SupportedLanguage(
        name="Ukrainian",
        code="uk",
        flag_url="https://flagcdn.com/w40/ua.png",
    ),
    SupportedLanguage(
        name="Korean",
        code="ko",
        flag_url="https://flagcdn.com/w40/kr.png",
    ),
    SupportedLanguage(
        name="Dutch",
        code="nl",
        flag_url="https://flagcdn.com/w40/nl.png",
    ),
    SupportedLanguage(
        name="Polish",
        code="pl",
        flag_url="https://flagcdn.com/w40/pl.png",
    ),
    SupportedLanguage(
        name="Turkish",
        code="tr",
        flag_url="https://flagcdn.com/w40/tr.png",
    ),
    SupportedLanguage(
        name="Vietnamese",
        code="vi",
        flag_url="https://flagcdn.com/w40/vn.png",
    ),
    SupportedLanguage(
        name="Swedish",
        code="sv",
        flag_url="https://flagcdn.com/w40/se.png",
    ),
    SupportedLanguage(
        name="Danish",
        code="da",
        flag_url="https://flagcdn.com/w40/dk.png",
    ),
    SupportedLanguage(
        name="Indonesian",
        code="id",
        flag_url="https://flagcdn.com/w40/id.png",
    ),
    SupportedLanguage(
        name="Finnish",
        code="fi",
        flag_url="https://flagcdn.com/w40/fi.png",
    ),
    SupportedLanguage(
        name="Chinese",
        code="zh",
        flag_url="https://flagcdn.com/w40/cn.png",
    ),
]


def validate_language_code(language: str) -> str:
    normalized = language.strip().lower()
    if normalized not in SUPPORTED_LANGUAGE_CODES:
        allowed = ", ".join(sorted(SUPPORTED_LANGUAGE_CODES))
        raise ValueError(f"Unsupported language code '{language}'. Supported: {allowed}")
    return normalized
