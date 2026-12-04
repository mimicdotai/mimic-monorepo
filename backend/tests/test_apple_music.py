import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app.auth import apple
from app.config import get_settings
from app.routers.apple import _name_from_apple
from app.services.apple_music import artwork_images, is_apple_music_id, map_song


@pytest.fixture
def apple_key(monkeypatch: pytest.MonkeyPatch):
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    for name, value in {
        "SPOTIFY_CLIENT_ID": "id",
        "SPOTIFY_CLIENT_SECRET": "client-secret-value",
        "JWT_SECRET_KEY": "jwt-secret-value-jwt-secret-value",
        "TOKEN_ENCRYPTION_KEY": "token-key-value",
        "APPLE_TEAM_ID": "TEAM123456",
        "APPLE_KEY_ID": "KEY1234567",
        "APPLE_SERVICES_ID": "com.mimic.learn.signin",
        # As a hosting dashboard stores it: one line with literal \n.
        "APPLE_PRIVATE_KEY": pem.replace("\n", "\\n"),
        "PUBLIC_API_URL": "https://api.example.com",
    }.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    apple._developer_token = None
    yield key.public_key()
    get_settings.cache_clear()
    apple._developer_token = None


def test_developer_token_is_signed_for_the_team(apple_key) -> None:
    token = apple.developer_token()
    assert jwt.get_unverified_header(token) == {"alg": "ES256", "kid": "KEY1234567", "typ": "JWT"}
    claims = jwt.decode(token, apple_key, algorithms=["ES256"])
    assert claims["iss"] == "TEAM123456"
    assert claims["exp"] > time.time()
    assert apple.developer_token() == token  # reused, not re-signed each request


def test_authorization_url_carries_the_app_address_in_its_state(apple_key) -> None:
    url = apple.build_apple_authorization_url(redirect_uri="acme://auth/callback")
    assert url.startswith("https://appleid.apple.com/auth/authorize?")
    assert "client_id=com.mimic.learn.signin" in url
    assert "redirect_uri=https%3A%2F%2Fapi.example.com%2Fauth%2Fapple%2Fcallback" in url
    assert "response_mode=form_post" in url
    state = url.split("state=", 1)[1]
    assert apple.parse_apple_state(state) == "acme://auth/callback"


def test_connect_ticket_round_trip_and_rejects_other_tokens(apple_key) -> None:
    ticket = apple.create_connect_ticket("user-1", "acme://auth/callback")
    assert apple.parse_connect_ticket(ticket) == ("user-1", "acme://auth/callback")
    state = apple.build_apple_authorization_url().split("state=", 1)[1]
    with pytest.raises(ValueError):
        apple.parse_connect_ticket(state)
    with pytest.raises(ValueError):
        apple.parse_connect_ticket("not-a-token")


def test_name_is_read_from_apples_first_sign_in_field() -> None:
    assert _name_from_apple(json.dumps({"name": {"firstName": "Ada", "lastName": "Lovelace"}})) == "Ada Lovelace"
    assert _name_from_apple(json.dumps({"name": {"firstName": "Ada"}})) == "Ada"
    assert _name_from_apple("not json") is None
    assert _name_from_apple(None) is None


def test_song_uses_the_shared_catalogue_id() -> None:
    song = map_song(
        {
            "id": "i.abc",
            "attributes": {
                "name": "Song",
                "artistName": "Artist",
                "albumName": "Album",
                "durationInMillis": 200000,
                "artwork": {"url": "https://img/{w}x{h}bb.jpg"},
                "playParams": {"id": "i.abc", "kind": "song", "catalogId": "12345"},
            },
        },
        storefront="no",
    )
    assert song is not None
    assert song["spotify_track_id"] == "am.12345"
    assert song["artists"] == ["Artist"]
    assert song["spotify_uri"] == "https://music.apple.com/no/song/12345"
    assert song["album_images"][0] == {"url": "https://img/640x640bb.jpg", "height": 640, "width": 640}
    assert song["album_images"][-1]["width"] == 64
    assert is_apple_music_id(song["spotify_track_id"])


def test_song_without_catalogue_id_falls_back_to_the_library_id() -> None:
    song = map_song(
        {"id": "i.upload", "attributes": {"name": "Home recording", "playParams": {"id": "i.upload", "kind": "song"}}},
        storefront=None,
    )
    assert song is not None
    assert song["spotify_track_id"] == "am.i.upload"
    assert song["spotify_uri"] is None
    assert song["artists"] == []


def test_music_videos_and_nameless_items_are_skipped() -> None:
    assert map_song({"id": "i.v", "attributes": {"name": "Clip", "playParams": {"kind": "musicVideo"}}}, storefront="us") is None
    assert map_song({"id": "i.x", "attributes": {}}, storefront="us") is None


def test_artwork_without_a_size_template_is_kept_as_is() -> None:
    assert artwork_images({"url": "https://img/fixed.jpg"}) == [
        {"url": "https://img/fixed.jpg", "height": None, "width": None}
    ]
    assert artwork_images(None) is None
    assert not is_apple_music_id("2Cn6FDEepWuWmwAnaU3rBN")


@pytest.mark.parametrize(
    "mangle",
    [
        lambda pem: pem,  # as downloaded
        lambda pem: pem.replace("\n", " "),  # line breaks became spaces
        lambda pem: pem.replace("\n", ""),  # line breaks removed
        lambda pem: pem.replace("\n", "\\n"),  # literal backslash-n
        lambda pem: '"' + pem.replace("\n", "\\n") + '"',  # quoted
        lambda pem: "".join(pem.splitlines()[1:-1]),  # only the body, no BEGIN/END lines
        lambda pem: pem.replace("\n", "\r\n") + "\r\n\r\n",  # Windows line ends
    ],
)
def test_private_key_is_read_however_it_was_pasted(apple_key, monkeypatch, mangle) -> None:
    import os

    pem = os.environ["APPLE_PRIVATE_KEY"].replace("\\n", "\n").strip()
    monkeypatch.setenv("APPLE_PRIVATE_KEY", mangle(pem))
    get_settings.cache_clear()
    apple._developer_token = None
    claims = jwt.decode(apple.developer_token(), apple_key, algorithms=["ES256"])
    assert claims["iss"] == "TEAM123456"


def test_unreadable_private_key_is_reported_without_echoing_it(apple_key, monkeypatch) -> None:
    monkeypatch.setenv("APPLE_PRIVATE_KEY", "not a key at all")
    get_settings.cache_clear()
    apple._developer_token = None
    with pytest.raises(apple.AppleNotConfiguredError) as error:
        apple.developer_token()
    assert "not a key" not in str(error.value)


def test_apples_refusal_says_what_to_check() -> None:
    import httpx

    refused = httpx.Response(400, json={"error": "invalid_client"})
    assert "invalid_client" in apple._token_error_message(refused)
    assert "APPLE_KEY_ID" in apple._token_error_message(refused)
    assert "invalid_grant" in apple._token_error_message(httpx.Response(400, json={"error": "invalid_grant"}))
    assert apple._token_error_message(httpx.Response(500, text="oops")) == (
        "Apple could not complete the sign-in (500)."
    )


def test_catalogue_song_must_be_the_same_recording() -> None:
    from app.services.apple_music import pick_catalog_song

    def song(song_id, name, artist, ms):
        return {"id": song_id, "attributes": {"name": name, "artistName": artist, "durationInMillis": ms}}

    results = [
        song("1", "Viking (Live)", "Mrs. GREEN APPLE", 240000),
        song("2", "Viking", "Someone Else", 184000),
        song("3", "Viking", "Mrs. GREEN APPLE", 250000),  # another version, wrong length
        song("4", "Viking", "Mrs. GREEN APPLE", 184300),
        song("5", "Viking", "Mrs. GREEN APPLE", 185900),
    ]
    assert pick_catalog_song(results, name="Viking", artists=["Mrs. GREEN APPLE"], duration_ms=184000) == "4"
    # Without a known length the title and artist decide.
    assert pick_catalog_song(results, name="Viking", artists=["Mrs. GREEN APPLE"], duration_ms=None) == "3"
    assert pick_catalog_song(results, name="Other", artists=["Mrs. GREEN APPLE"], duration_ms=184000) is None
    assert pick_catalog_song([], name="Viking", artists=["Mrs. GREEN APPLE"], duration_ms=184000) is None
