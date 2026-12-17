from urllib.parse import parse_qs, urlparse

import pytest

from app.auth import google
from app.auth.google import (
    YOUTUBE_WRITE_SCOPE,
    build_google_authorization_url,
    granted_playlist_access,
    granted_youtube_access,
    playlist_access_user_id,
)
from app.services.playlist_export import FAILED, LIMIT, NEEDS_PERMISSION, _Refused, _youtube_reason


@pytest.fixture(autouse=True)
def _google_set_up(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = google.get_settings().model_copy(
        update={"google_client_id": "client", "google_client_secret": "secret"}
    )
    monkeypatch.setattr(google, "get_settings", lambda: settings)


def _query(url: str) -> dict[str, list[str]]:
    return parse_qs(urlparse(url).query)


def test_sign_in_does_not_ask_to_add_playlists() -> None:
    query = _query(build_google_authorization_url(redirect_uri="mimic://auth"))
    assert YOUTUBE_WRITE_SCOPE not in query["scope"][0].split()
    assert playlist_access_user_id(query["state"][0]) is None


def test_playlist_access_asks_for_it_and_remembers_who() -> None:
    query = _query(
        build_google_authorization_url(
            redirect_uri="mimic://auth", playlist_access_for="user-1", login_hint="someone@example.com"
        )
    )
    assert YOUTUBE_WRITE_SCOPE in query["scope"][0].split()
    assert query["login_hint"] == ["someone@example.com"]
    assert playlist_access_user_id(query["state"][0]) == "user-1"


def test_granted_scopes() -> None:
    read = {"scope": "openid https://www.googleapis.com/auth/youtube.readonly"}
    write = {"scope": f"openid {YOUTUBE_WRITE_SCOPE}"}
    assert granted_youtube_access(read) and not granted_playlist_access(read)
    assert granted_youtube_access(write) and granted_playlist_access(write)
    assert not granted_youtube_access({"scope": "openid email"})


def test_youtube_refusals() -> None:
    assert _youtube_reason(_Refused(403, '{"reason": "quotaExceeded"}')) == LIMIT
    assert _youtube_reason(_Refused(403, '{"reason": "insufficientPermissions"}')) == NEEDS_PERMISSION
    assert _youtube_reason(_Refused(401, "")) == NEEDS_PERMISSION
    assert _youtube_reason(_Refused(404, '{"reason": "videoNotFound"}')) == FAILED
