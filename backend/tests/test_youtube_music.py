import pytest

from app.services.youtube_music import (
    is_youtube_id,
    map_video,
    parse_duration_ms,
    parse_video_title,
    thumbnail_images,
)


@pytest.mark.parametrize(
    ("title", "channel", "expected"),
    [
        # YouTube's own album uploads
        ("Lemon", "Kenshi Yonezu - Topic", ("Lemon", ["Kenshi Yonezu"])),
        ("La vie en rose", "Édith Piaf - Topic", ("La vie en rose", ["Édith Piaf"])),
        # "Artist - Song" with decoration
        ("Stromae - Papaoutai (Official Music Video)", "StromaeVEVO", ("Papaoutai", ["Stromae"])),
        ("BTS (방탄소년단) 'Dynamite' Official MV", "HYBE LABELS", ("Dynamite", ["BTS (방탄소년단)"])),
        ("Don't Stop Me Now (Official Video)", "Queen Official", ("Don't Stop Me Now", ["Queen"])),
        ("Måneskin - ZITTI E BUONI [Lyrics] 4K", "Some Uploader", ("ZITTI E BUONI", ["Måneskin"])),
        ("Rosalía – Malamente (Official Video)", "RosaliaVEVO", ("Malamente", ["Rosalía"])),
        ("Angèle - Balance Ton Quoi [CLIP OFFICIEL]", "Angèle", ("Balance Ton Quoi", ["Angèle"])),
        # Japanese quoting
        ("YOASOBI「夜に駆ける」 Official Music Video", "Ayase / YOASOBI", ("夜に駆ける", ["YOASOBI"])),
        ("米津玄師 『Lemon』", "Kenshi Yonezu  米津玄師", ("Lemon", ["米津玄師"])),
        # No artist in the title: the channel is the artist
        ("Bella Ciao (Official Audio)", "Manu Pilas Official", ("Bella Ciao", ["Manu Pilas"])),
        ("Papaoutai", "StromaeVEVO", ("Papaoutai", ["Stromae"])),
        # The artist is recognised by the channel's name, wherever it stands
        ("odol - 望み (Official Music Video)", "odol", ("望み", ["odol"])),
        ("望み / odol", "odol", ("望み", ["odol"])),
        ("odol / 望み", "odol", ("望み", ["odol"])),
        ("odol 望み", "odol", ("望み", ["odol"])),
        ("望み odol", "odol", ("望み", ["odol"])),
        ("Olodum", "Olo", ("Olodum", ["Olo"])),
    ],
)
def test_song_and_artist_are_read_from_video_titles(title, channel, expected) -> None:
    assert parse_video_title(title, channel) == expected


def test_durations() -> None:
    assert parse_duration_ms("PT3M45S") == 225000
    assert parse_duration_ms("PT1H2M3S") == 3723000
    assert parse_duration_ms("PT45S") == 45000
    assert parse_duration_ms("P0D") == 0
    assert parse_duration_ms("") is None
    assert parse_duration_ms(None) is None


def _item(video_id="abc123DEF45", title="Stromae - Papaoutai (Official Video)", channel="StromaeVEVO"):
    return {
        "snippet": {
            "title": title,
            "videoOwnerChannelTitle": channel,
            "thumbnails": {
                "default": {"url": "https://i/d.jpg", "width": 120, "height": 90},
                "high": {"url": "https://i/h.jpg", "width": 480, "height": 360},
            },
        },
        "contentDetails": {"videoId": video_id},
    }


def _details(category="10", duration="PT3M52S"):
    return {"snippet": {"categoryId": category}, "contentDetails": {"duration": duration}}


def test_music_video_becomes_a_track() -> None:
    song = map_video(_item(), _details())
    assert song == {
        "spotify_track_id": "yt.abc123DEF45",
        "name": "Papaoutai",
        "artists": ["Stromae"],
        "album_name": None,
        "album_images": [
            {"url": "https://i/h.jpg", "height": 360, "width": 480},
            {"url": "https://i/d.jpg", "height": 90, "width": 120},
        ],
        "duration_ms": 232000,
        "spotify_uri": "https://music.youtube.com/watch?v=abc123DEF45",
    }
    assert is_youtube_id(song["spotify_track_id"])


def test_videos_that_are_not_songs_are_skipped() -> None:
    assert map_video(_item(), _details(category="27")) is None  # a tutorial
    assert map_video(_item(), _details(category="22")) is not None  # a band's own upload
    assert map_video(_item(), _details(category="22", duration="PT42M")) is None  # a vlog
    assert map_video(_item(), _details(category="22", duration="PT20S")) is None  # a clip
    assert map_video(_item(), None) is None  # details missing: deleted or private
    deleted = _item(title="Deleted video", channel=None)
    assert map_video(deleted, _details()) is None


def test_thumbnails_are_largest_first() -> None:
    assert thumbnail_images(None) is None
    assert not is_youtube_id("am.123")


def test_original_language_title_is_preferred() -> None:
    from app.services.youtube_music import original_title

    details = {
        "snippet": {"defaultAudioLanguage": "ja"},
        "localizations": {"en": {"title": "Nozomi"}, "ja": {"title": "望み"}},
    }
    assert original_title("Nozomi", details) == "望み"
    assert original_title("Nozomi", {"snippet": {"defaultAudioLanguage": "ja"}}) == "Nozomi"
    assert original_title("Nozomi", {"snippet": {}, "localizations": {"ja": {"title": "望み"}}}) == "Nozomi"


def test_song_is_found_by_artist_and_length_when_the_title_is_romanised() -> None:
    from app.services.lrclib_api import pick_by_length

    songs = [
        {"id": 1, "trackName": "身体", "artistName": "odol", "duration": 224.0, "plainLyrics": "か"},
        {"id": 2, "trackName": "望み", "artistName": "odol", "duration": 212.0, "plainLyrics": "の"},
        {"id": 3, "trackName": "Odol", "artistName": "Rippps", "duration": 212.0, "plainLyrics": "la"},
        {"id": 4, "trackName": "未来", "artistName": "odol", "duration": 223.0, "plainLyrics": "み"},
    ]
    assert pick_by_length(songs, artists=["odol"], duration_seconds=212)["trackName"] == "望み"
    # Two different songs of the same length: no guessing.
    assert pick_by_length(songs, artists=["odol"], duration_seconds=223.5) is None
    assert pick_by_length(songs, artists=["odol"], duration_seconds=100) is None
    assert pick_by_length(songs, artists=["someone else"], duration_seconds=212) is None
