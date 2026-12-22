"""Songs in a list say whether they can be played along, so a missing Play button is expected."""

import asyncio

from app.routers.playlists import PlaylistTrackResponse
from app.routers.songs import SongResponse
from app.services import song_search, tracks
from app.services.song_search import FoundSong


def _song(track_id: str, *, has_lyrics: bool = True) -> FoundSong:
    return FoundSong(
        spotify_track_id=track_id,
        name=track_id,
        artists=["Someone"],
        album_name=None,
        duration_ms=None,
        has_lyrics=has_lyrics,
    )


def test_found_songs_say_whether_they_can_be_played_along(monkeypatch):
    asked: list[list[str]] = []

    async def timed(session, track_ids):
        asked.append(list(track_ids))
        return {"timed"}

    monkeypatch.setattr(tracks, "timed_track_ids", timed)
    songs = [_song("timed"), _song("untimed"), _song("unchecked", has_lyrics=False)]

    marked = asyncio.run(song_search.mark_timed(None, songs))

    assert [song.has_timings for song in marked] == [True, False, None]
    # A song whose lyrics were never looked up is not asked about: nothing is known of it yet.
    assert asked == [["timed", "untimed"]]


def test_the_answer_reaches_the_app():
    song = _song("untimed")
    song.has_timings = False
    assert SongResponse(**vars(song)).has_timings is False
    assert SongResponse(**vars(_song("unchecked", has_lyrics=False))).has_timings is None
    assert "has_timings" in PlaylistTrackResponse.model_fields


def test_no_songs_asks_the_database_nothing():
    class NoDatabase:
        async def execute(self, *args, **kwargs):  # pragma: no cover - must not be reached
            raise AssertionError("asked the database about no songs")

    assert asyncio.run(tracks.timed_track_ids(NoDatabase(), [])) == set()


def test_songs_are_asked_about_once_and_by_their_time_stamps():
    seen = {}

    class Rows:
        def scalars(self):
            return self

        def all(self):
            return ["a"]

    class Database:
        async def execute(self, statement):
            seen["sql"] = str(statement.compile(compile_kwargs={"literal_binds": True}))
            return Rows()

    assert asyncio.run(tracks.timed_track_ids(Database(), ["a", "b", "a"])) == {"a"}
    assert "synced_lyrics LIKE '%[%:%]%'" in seen["sql"]
    assert seen["sql"].count("'a'") == 1
