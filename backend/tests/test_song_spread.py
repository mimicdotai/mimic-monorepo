"""The popular songs are not taken over by one artist."""

from app.services.song_search import FoundSong, spread_artists


def _song(number: int, artist: str) -> FoundSong:
    return FoundSong(str(number), f"Song {number}", [artist], None, None)


def test_an_artist_holds_two_places_while_there_are_others():
    songs = [_song(n, "One Band") for n in range(10)] + [_song(20 + n, f"Other {n}") for n in range(6)]
    shown = spread_artists(songs, 8)
    assert [song.artists[0] for song in shown].count("One Band") == 2
    assert len(shown) == 8


def test_the_order_is_kept():
    songs = [_song(1, "A"), _song(2, "A"), _song(3, "A"), _song(4, "B")]
    assert [song.spotify_track_id for song in spread_artists(songs, 3)] == ["1", "2", "4"]


def test_more_of_an_artist_fills_a_list_that_would_fall_short():
    songs = [_song(n, "One Band") for n in range(5)] + [_song(9, "Other")]
    shown = spread_artists(songs, 6)
    assert len(shown) == 6
    assert [song.spotify_track_id for song in shown[:3]] == ["0", "1", "9"]
