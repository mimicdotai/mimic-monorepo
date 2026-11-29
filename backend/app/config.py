from functools import lru_cache
from typing import Self

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCALHOST_SPOTIFY_CALLBACKS = frozenset(
    {
        "http://127.0.0.1:8000/auth/spotify/callback",
        "http://localhost:8000/auth/spotify/callback",
    }
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    spotify_client_id: str
    spotify_client_secret: str
    spotify_redirect_uri: str = "http://127.0.0.1:8000/auth/spotify/callback"
    # Public API origin (no trailing slash). When set, Spotify OAuth uses
    # {public_api_url}/auth/spotify/callback unless SPOTIFY_REDIRECT_URI is non-localhost.
    public_api_url: str | None = None

    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7  # 7 days

    spotify_scopes: str = (
        "user-read-email user-read-private playlist-read-private "
        "playlist-read-collaborative user-library-read"
    )

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/mimic"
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

    s3_url: str | None = None
    s3_access_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_bucket: str = "mimic"
    r2_public_base_url: str | None = None

    flashcard_generate_rate_limit: int = 10
    flashcard_generate_rate_window_seconds: int = 60

    track_image_cache_ttl_seconds: int = 86400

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
    def normalize_database_url(cls, value: str) -> str:
        if value.startswith("postgresql://"):
            value = value.replace("postgresql://", "postgresql+asyncpg://", 1)
        value = value.replace("sslmode=require", "ssl=require")
        value = value.replace("&channel_binding=require", "")
        value = value.replace("?channel_binding=require&", "?")
        value = value.replace("?channel_binding=require", "")
        return value.strip("'\"")


@lru_cache
def get_settings() -> Settings:
    return Settings()
