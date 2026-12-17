from app.data.supported_languages import SUPPORTED_LANGUAGE_CODES
from app.services.song_discovery import REGIONS, SPOTIFY_GENRES, map_spotify_track


def test_every_language_has_somewhere_to_look() -> None:
    assert SUPPORTED_LANGUAGE_CODES <= set(REGIONS)
    assert SUPPORTED_LANGUAGE_CODES <= set(SPOTIFY_GENRES)


def test_spotify_track_fields() -> None:
    song = map_spotify_track(
        {
            "id": "abc",
            "name": "Canzone",
            "uri": "spotify:track:abc",
            "duration_ms": 200000,
            "artists": [{"name": "Artista"}],
            "album": {"name": "Disco", "images": [{"url": "http://img", "height": 640, "width": 640}]},
        }
    )
    assert song == {
        "spotify_track_id": "abc",
        "name": "Canzone",
        "artists": ["Artista"],
        "album_name": "Disco",
        "album_images": [{"url": "http://img", "height": 640, "width": 640}],
        "duration_ms": 200000,
        "spotify_uri": "spotify:track:abc",
    }
    assert map_spotify_track({"id": None, "name": "x"}) is None
    assert map_spotify_track({"id": "a", "name": "x", "is_local": True}) is None


def test_apple_music_has_a_fallback_search_for_every_language() -> None:
    from app.services.song_discovery import APPLE_SEARCH_TERMS

    assert SUPPORTED_LANGUAGE_CODES <= set(APPLE_SEARCH_TERMS)
