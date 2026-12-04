import pytest

from app.services.starter_playlists import parse_playlist_id


@pytest.mark.parametrize(
    "value",
    [
        "37i9dQZF1DXcBWIGoYBM5M",
        "spotify:playlist:37i9dQZF1DXcBWIGoYBM5M",
        "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
        "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=abc123",
        "  https://open.spotify.com/intl-it/playlist/37i9dQZF1DXcBWIGoYBM5M  ",
    ],
)
def test_parse_playlist_id_accepts_links_uris_and_ids(value: str) -> None:
    assert parse_playlist_id(value) == "37i9dQZF1DXcBWIGoYBM5M"


@pytest.mark.parametrize("value", [None, "", "   ", "not a playlist"])
def test_parse_playlist_id_rejects_empty_or_unrelated_text(value: str | None) -> None:
    assert parse_playlist_id(value) is None


def test_languages_with_a_starter_playlist_by_default() -> None:
    from app.services.starter_playlists import starter_playlist_id

    assert starter_playlist_id("ja") == "2Cn6FDEepWuWmwAnaU3rBN"
    assert starter_playlist_id("ko") == "3Ks9Waw7zRJuvXHmYabFgi"
    assert starter_playlist_id("fr") == "5gscdFUDtPZoEQz2FZzey2"
    assert starter_playlist_id("pt") is None


def test_youtube_starter_playlists_are_read_from_links_and_ids() -> None:
    from app.services.starter_playlists import parse_youtube_playlist_id

    link = "https://music.youtube.com/playlist?list=PLQALhOSN6_g4&si=ioJ5M-Ven03KFLj2&drli=1"
    assert parse_youtube_playlist_id(link) == "PLQALhOSN6_g4"
    assert parse_youtube_playlist_id("PLU9RA-gK9RwU") == "PLU9RA-gK9RwU"
    assert parse_youtube_playlist_id("  ") is None
    assert parse_youtube_playlist_id("not a playlist!") is None


def test_youtube_starter_playlists_have_their_own_covers(monkeypatch) -> None:
    from app.config import get_settings
    from app.services.starter_playlists import starter_cover_path, starter_cover_url

    for name, value in {
        "SPOTIFY_CLIENT_ID": "id",
        "SPOTIFY_CLIENT_SECRET": "client-secret-value",
        "JWT_SECRET_KEY": "jwt-secret-value-jwt-secret-value",
        "TOKEN_ENCRYPTION_KEY": "token-key-value",
        "PUBLIC_API_URL": "https://api.example.com/",
    }.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    try:
        for language in ("ja", "de", "ko", "es", "fr", "it"):
            assert starter_cover_path(language) is not None
        assert starter_cover_url("yt.PLQALhOSN6_g4") == "https://api.example.com/starter-covers/ja.jpg"
        assert starter_cover_url("yt.PLe7Mta7S3cvc") == "https://api.example.com/starter-covers/it.jpg"
        assert starter_cover_url("yt.someOtherPlaylist") is None
        assert starter_cover_url("2Cn6FDEepWuWmwAnaU3rBN") is None
        assert starter_cover_path("../x") is None
        assert starter_cover_path("ru") is None
    finally:
        get_settings.cache_clear()
