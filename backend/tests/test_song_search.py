from app.services.song_search import FoundSong, _like, rank


def _song(name: str, *, in_library: bool = False) -> FoundSong:
    return FoundSong(spotify_track_id=name, name=name, artists=["Someone"], album_name=None, duration_ms=None, in_library=in_library)


def test_titles_that_start_with_the_search_come_first():
    songs = [_song("By the sunny road"), _song("Someone else"), _song("Sunny day"), _song("Sunny", in_library=True)]
    ordered = sorted(songs, key=lambda song: rank("sunny", song))
    assert [song.name for song in ordered] == ["Sunny", "Sunny day", "By the sunny road", "Someone else"]


def test_signs_with_a_meaning_in_a_search_pattern_are_taken_as_typed():
    assert _like("100%_a") == "%100\\%\\_a%"
