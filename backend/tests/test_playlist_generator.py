from app.services.playlist_generator import (
    POPULAR,
    PoolSong,
    all_tags,
    choose_songs,
    clamp_count,
    is_generated,
    tag_groups,
)


def _song(track_id: str, *, words: int, tags: set[str] | None = None, artist: str | None = None) -> PoolSong:
    return PoolSong(
        spotify_track_id=track_id,
        name=f"Song {track_id}",
        artists=[artist or f"Artist {track_id}"],
        album_images=None,
        duration_ms=200_000,
        popularity=1,
        words=words,
        tags=tags or set(),
    )


def test_tags_offered() -> None:
    assert "Where it is from" not in dict(tag_groups("ja"))
    assert "Anime songs" not in all_tags("ja")
    assert POPULAR in all_tags(None)


def test_songs_that_fit_the_picked_tags_come_first() -> None:
    pool = [_song(str(index), words=100) for index in range(20)]
    pool[7].tags = {"Rock"}
    pool[12].tags = {"Rock", "Happy"}
    chosen, matched = choose_songs(pool, tags=["Rock", "Happy"], level="new", count=5, seed=3)
    assert [song.spotify_track_id for song in chosen[:2]] == ["12", "7"]
    assert matched == 2
    assert len(chosen) == 5


def test_level_decides_between_songs_with_few_and_many_words() -> None:
    pool = [_song(str(index), words=50 + index * 20) for index in range(30)]
    easy, _ = choose_songs(pool, tags=[], level="new", count=6, seed=1)
    hard, _ = choose_songs(pool, tags=[], level="good", count=6, seed=1)
    assert sum(song.words for song in easy) < sum(song.words for song in hard)


def test_one_artist_does_not_fill_the_playlist() -> None:
    pool = [_song(str(index), words=100, artist="Same Band") for index in range(10)]
    pool += [_song(f"x{index}", words=100) for index in range(10)]
    chosen, _ = choose_songs(pool, tags=[], level="some", count=8, seed=5)
    assert sum(1 for song in chosen if song.artists == ["Same Band"]) == 2


def test_a_new_seed_gives_another_mix() -> None:
    pool = [_song(str(index), words=100) for index in range(40)]
    first, _ = choose_songs(pool, tags=[], level="some", count=10, seed=1)
    second, _ = choose_songs(pool, tags=[], level="some", count=10, seed=2)
    assert [song.spotify_track_id for song in first] != [song.spotify_track_id for song in second]


def test_count_and_ids() -> None:
    assert clamp_count(1) == 5
    assert clamp_count(500) == 40
    assert clamp_count(None) == 15
    assert is_generated("mimic.abc")
    assert not is_generated("yt.abc")
    assert choose_songs([], tags=["Pop"], level="new", count=5) == ([], 0)


def test_songs_the_learner_has_only_fill_gaps() -> None:
    pool = [_song(f"old{index}", words=50, tags={"Rock"}) for index in range(5)]
    for song in pool:
        song.owned = True
    pool += [_song(f"new{index}", words=50) for index in range(3)]
    songs, _ = choose_songs(pool, tags=["Rock"], level="new", count=5, seed=1)
    ids = [song.spotify_track_id for song in songs]
    assert ids[:3] == sorted(ids[:3]) or set(ids[:3]) == {"new0", "new1", "new2"}
    assert set(ids[:3]) == {"new0", "new1", "new2"}
    assert all(track_id.startswith("old") for track_id in ids[3:])


def test_songs_the_learner_already_has_are_never_chosen() -> None:
    from app.services.playlist_generator import PoolSong, choose_songs

    def song(track_id: str, owned: bool) -> PoolSong:
        return PoolSong(track_id, track_id, [track_id], None, None, popularity=1, words=50, owned=owned)

    chosen, _ = choose_songs([song("mine", True), song("new", False)], tags=[], level="new", count=5)
    assert [item.spotify_track_id for item in chosen] == ["new"]
    assert choose_songs([song("mine", True)], tags=[], level="new", count=5) == ([], 0)
