from app.services.lyric_timing import parse_synced_lyrics


def test_parses_line_start_times_in_song_order() -> None:
    synced = "[00:12.50] 鉄道橋の下で\n[01:02.03]夕焼け空が\n\n[00:01.00]\nplain line"
    assert parse_synced_lyrics(synced) == [(12_500, "鉄道橋の下で"), (62_030, "夕焼け空が")]


def test_a_line_with_two_stamps_is_listed_twice() -> None:
    assert parse_synced_lyrics("[00:10.00][01:10.00]la la") == [(10_000, "la la"), (70_000, "la la")]


def test_missing_synced_lyrics_give_no_timings() -> None:
    assert parse_synced_lyrics(None) == []
