import pytest
from pydantic import ValidationError

from app.config import Settings
from app.database_url import DEFAULT_DATABASE_URL

REQUIRED = {
    "SPOTIFY_CLIENT_ID": "id",
    "SPOTIFY_CLIENT_SECRET": "client-secret-value",
    "JWT_SECRET_KEY": "jwt-secret-value",
    "TOKEN_ENCRYPTION_KEY": "token-key-value",
}
DATABASE_VARIABLES = (
    "DATABASE_URL",
    "DATABASE_PRIVATE_URL",
    "DATABASE_PUBLIC_URL",
    "POSTGRES_URL",
    "POSTGRESQL_URL",
    "PGHOST",
    "PGPORT",
    "PGUSER",
    "PGPASSWORD",
    "PGDATABASE",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DB",
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in DATABASE_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    for name, value in REQUIRED.items():
        monkeypatch.setenv(name, value)


def load() -> Settings:
    return Settings(_env_file=None)  # type: ignore[call-arg]


def test_plain_railway_url_becomes_asyncpg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres:pw@postgres.railway.internal:5432/railway")
    assert load().database_url == "postgresql+asyncpg://postgres:pw@postgres.railway.internal:5432/railway"


def test_unset_database_url_uses_the_local_default() -> None:
    assert load().database_url == DEFAULT_DATABASE_URL


def test_empty_database_url_is_rejected_with_a_readable_message(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    with pytest.raises(ValidationError) as caught:
        load()
    assert "DATABASE_URL is set but empty" in str(caught.value)


def test_validation_errors_do_not_echo_secret_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "hunter2-is-not-an-address")
    monkeypatch.delenv("JWT_SECRET_KEY")
    with pytest.raises(ValidationError) as caught:
        load()
    message = str(caught.value)
    assert "hunter2" not in message
    assert "client-secret-value" not in message
    assert "token-key-value" not in message


def test_ai_features_limits_which_features_use_the_model(monkeypatch: pytest.MonkeyPatch) -> None:
    assert load().ai_enabled_for("meaning") is False  # no key at all

    monkeypatch.setenv("OPENAI_COMPATIBLE_KEY", "key")
    assert load().ai_enabled_for("cards") is True  # default: everything

    monkeypatch.setenv("AI_FEATURES", "meaning")
    settings = load()
    assert settings.ai_enabled_for("meaning") is True
    assert settings.ai_enabled_for("cards") is False
    assert settings.ai_enabled_for("translation") is False
