from contextvars import ContextVar
from functools import lru_cache
from typing import Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.database_url import DEFAULT_DATABASE_URL, resolve_database_url

LOCALHOST_SPOTIFY_CALLBACKS = frozenset(
    {
        "http://127.0.0.1:8000/auth/spotify/callback",
        "http://localhost:8000/auth/spotify/callback",
    }
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        # Settings hold secrets: never echo a rejected value into an error message or a log.
        hide_input_in_errors=True,
    )

    spotify_client_id: str
    spotify_client_secret: str
    spotify_redirect_uri: str = "http://127.0.0.1:8000/auth/spotify/callback"
    # Public API origin (no trailing slash). When set, Spotify OAuth uses
    # {public_api_url}/auth/spotify/callback unless SPOTIFY_REDIRECT_URI is non-localhost.
    public_api_url: str | None = None

    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7  # 7 days

    # The playlist-modify scopes are only used to save the onboarding starter playlist, and
    # user-modify-playback-state to start a song at a chosen lyric line.
    spotify_scopes: str = (
        "user-read-email user-read-private playlist-read-private "
        "playlist-read-collaborative user-library-read "
        "playlist-modify-public playlist-modify-private "
        "user-modify-playback-state user-read-playback-state"
    )

    # Playlist suggested to new users, per study language: a Spotify playlist link or id.
    # The defaults are Mimic's own starter playlists; an environment variable replaces one, and
    # a language left as None gets no suggestion.
    starter_playlist_ja: str | None = "2Cn6FDEepWuWmwAnaU3rBN"
    starter_playlist_it: str | None = "2SoEmG2XW40yGSI8fQAmZQ"
    starter_playlist_fr: str | None = "5gscdFUDtPZoEQz2FZzey2"
    starter_playlist_ne: str | None = None
    starter_playlist_no: str | None = None
    starter_playlist_es: str | None = "7j55lbuwODPPrKkSUY8inv"
    starter_playlist_pt: str | None = None
    starter_playlist_de: str | None = "4WhBPH9Qi4CdsGsgsPWz2n"
    starter_playlist_ru: str | None = None
    starter_playlist_uk: str | None = None
    starter_playlist_ko: str | None = "3Ks9Waw7zRJuvXHmYabFgi"
    starter_playlist_nl: str | None = None
    starter_playlist_pl: str | None = None
    starter_playlist_tr: str | None = None
    starter_playlist_vi: str | None = None
    starter_playlist_sv: str | None = None
    starter_playlist_da: str | None = None
    starter_playlist_id: str | None = None
    starter_playlist_fi: str | None = None
    starter_playlist_zh: str | None = None

    # The same suggestion for people who sign in with YouTube Music: a YouTube playlist link
    # or id per study language. A JSON object in the environment replaces the whole set.
    starter_youtube_playlists: dict[str, str] = {
        "ja": "PLQALhOSN6_g4",
        "de": "PLU9RA-gK9RwU",
        "ko": "PLdJR2AmijQ7k",
        "es": "PLED5wu0mpExY",
        "fr": "PLP6SR2k9HVS8",
        "it": "PLe7Mta7S3cvc",
    }

    database_url: str = Field(default=DEFAULT_DATABASE_URL, validate_default=True)
    token_encryption_key: str

    # Optional dedicated Spotify account for server-side public playlist lookups.
    # Get this by logging in once and copying the refresh token from the OAuth response.
    spotify_service_refresh_token: str | None = None

    # Lyrics come from LRCLIB (free, no key). It asks clients to identify themselves:
    # set LRCLIB_USER_AGENT to "<app>/<version> (<homepage or contact email>)".
    lrclib_api_url: str = "https://lrclib.net"
    lrclib_user_agent: str = "Mimic/0.1.0"

    openai_compatible_url: str = "https://api.openai.com/v1"
    openai_compatible_key: str | None = None
    model_name: str = "gpt-4o-mini"
    openai_tts_model: str = "tts-1"
    openai_tts_voice: str = "nova"
    openai_request_timeout_seconds: int = 60
    # Answer words from the server's own copy of Wiktionary, loading a language's file into
    # the database the first time a word of that language is looked up. Off: Wiktionary is
    # asked for every word, as before.
    local_wiktionary: bool = True
    # Which features use the AI model when a key is set: "all", or a comma-separated list of
    # "meaning", "cards" and "translation". The rest use dictionaries and machine translation.
    ai_features: str = "all"
    # LYRIC_TRANSLATION=false: nothing from a song's lyrics goes to an AI model or a machine
    # translation service (DeepL, MyMemory), and translations made earlier are not shown.
    # Word meanings then come from the dictionaries alone. For lyrics licensed on terms
    # that do not allow machine translation.
    lyric_translation: bool = True

    # Without OPENAI_COMPATIBLE_KEY, flashcards and line translations are filled from free
    # dictionaries and machine translation. DeepL is used when a key is set, otherwise MyMemory;
    # MYMEMORY_EMAIL (any contact address) raises MyMemory's daily allowance.
    deepl_api_key: str | None = None
    deepl_api_url: str = "https://api-free.deepl.com"
    mymemory_email: str | None = None

    # The key to the private page of card reports (/reports): a long password of the owner's
    # own making, set as REPORTS_KEY. Without it the page does not exist.
    reports_key: str | None = None

    # Contact address shown on the public privacy policy page (/privacy).
    # A public address, so it lives here; SUPPORT_EMAIL in the environment replaces it.
    support_email: str | None = "support@mimicapp.net"

    # Apple sign-in and Apple Music. All four come from the Apple Developer account:
    # the team id, the id of a key with "Sign in with Apple" and "MusicKit" enabled, that
    # key's .p8 file contents, and the Services ID used for Sign in with Apple on the web.
    apple_team_id: str | None = None
    apple_key_id: str | None = None
    apple_private_key: str | None = None
    apple_services_id: str | None = None

    # Google sign-in with read access to YouTube playlists (YouTube Music). Both come from a
    # "Web application" OAuth client in the Google Cloud console.
    google_client_id: str | None = None
    google_client_secret: str | None = None
    # The code Google Search Console gives to prove the website is ours ("HTML tag" method: the
    # value of content="..."). Not a secret. Shown on the home page so Google can read it.
    google_site_verification: str | None = None

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def apple_configured(self) -> bool:
        return bool(
            self.apple_team_id and self.apple_key_id and self.apple_private_key and self.apple_services_id
        )

    s3_url: str | None = None
    s3_access_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_bucket: str = "mimic"
    r2_public_base_url: str | None = None

    flashcard_generate_rate_limit: int = 10
    flashcard_generate_rate_window_seconds: int = 60

    track_image_cache_ttl_seconds: int = 86400

    @property
    def lyrics_may_be_translated(self) -> bool:
        """Whether this request may send lyrics to an AI model or a machine translation service:
        the server allows it (LYRIC_TRANSLATION) and the learner did not turn it off."""
        return self.lyric_translation and not _learner_turned_it_off.get()

    def ai_enabled_for(self, feature: str) -> bool:
        if not self.openai_compatible_key or not self.lyrics_may_be_translated:
            return False  # every feature listed here reads lyrics
        chosen = {item.strip().lower() for item in self.ai_features.split(",") if item.strip()}
        return "all" in chosen or feature in chosen

    @field_validator("public_api_url", mode="before")
    @classmethod
    def normalize_public_api_url(cls, value: str | None) -> str | None:
        if value is None or not str(value).strip():
            return None
        return str(value).strip().rstrip("/")

    @model_validator(mode="after")
    def resolve_spotify_redirect_uri(self) -> Self:
        if (
            self.public_api_url
            and self.spotify_redirect_uri.rstrip("/") in LOCALHOST_SPOTIFY_CALLBACKS
        ):
            object.__setattr__(
                self,
                "spotify_redirect_uri",
                f"{self.public_api_url}/auth/spotify/callback",
            )
        return self

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: object) -> str:
        # Repairs common paste mistakes and falls back to other database variables; see
        # app/database_url.py. Raises with a description of the problem, never the value.
        raw = None if value == DEFAULT_DATABASE_URL else value
        return resolve_database_url(raw).url


# The learner's own "AI and machine translation" setting, for the request being answered.
_learner_turned_it_off: ContextVar[bool] = ContextVar("learner_turned_machine_help_off", default=False)


def use_machine_help(allowed: bool) -> None:
    """Set for a request from the learner's settings: off means nothing of theirs goes to an
    AI model or to DeepL / MyMemory, and translations made earlier are not shown to them."""
    _learner_turned_it_off.set(not allowed)


@lru_cache
def get_settings() -> Settings:
    return Settings()
