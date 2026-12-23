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


def test_same_artist_is_the_whole_name():
    from app.services.song_discovery import same_artist

    assert same_artist("Jay Chou", ["jay chou", "Lara Liang"])
    assert not same_artist("Jay", ["Jay Chou"])


def test_title_alone_finds_a_song_filed_under_the_name_in_its_own_script():
    from app.services.lrclib_api import pick_by_title

    records = [
        {"id": 1, "trackName": "謝謝你曾經愛過我", "artistName": "潘越雲", "duration": 279, "plainLyrics": "謝謝你"},
        {"id": 2, "trackName": "謝謝你曾經愛過我", "artistName": "別人", "duration": 240, "plainLyrics": "謝謝你"},
        {"id": 3, "trackName": "另一首歌", "artistName": "潘越雲", "duration": 279, "plainLyrics": "另一首"},
    ]
    picked = pick_by_title(records, title_raw="謝謝你曾經愛過我", title_clean="謝謝你曾經愛過我", duration_seconds=278)
    assert picked["id"] == 1
    # A title in Latin letters is shared by too many songs to go by length alone.
    latin = [{"id": 4, "trackName": "Home", "artistName": "X", "duration": 200, "plainLyrics": "la la"}]
    assert pick_by_title(latin, title_raw="Home", title_clean="Home", duration_seconds=200) is None


def test_a_youtube_channels_uploads_playlist() -> None:
    from app.services.youtube_music import uploads_playlist_id

    assert uploads_playlist_id("UCabc123") == "UUabc123"
    assert uploads_playlist_id(None) is None
    assert uploads_playlist_id("PLabc") is None


def test_clips_are_not_taken_from_a_channel() -> None:
    from app.services.song_discovery import _song_length

    assert _song_length({"duration_ms": 200_000})
    assert not _song_length({"duration_ms": 20_000})
    assert not _song_length({"duration_ms": None})
    assert not _song_length({"duration_ms": 45 * 60_000})
