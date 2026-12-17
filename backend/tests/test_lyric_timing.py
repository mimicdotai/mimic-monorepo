from app.services.lyric_timing import parse_synced_lyrics


def test_parses_line_start_times_in_song_order() -> None:
    synced = "[00:12.50] 鉄道橋の下で\n[01:02.03]夕焼け空が\n\n[00:01.00]\nplain line"
    assert parse_synced_lyrics(synced) == [(12_500, "鉄道橋の下で"), (62_030, "夕焼け空が")]


def test_a_line_with_two_stamps_is_listed_twice() -> None:
    assert parse_synced_lyrics("[00:10.00][01:10.00]la la") == [(10_000, "la la"), (70_000, "la la")]


def test_missing_synced_lyrics_give_no_timings() -> None:
    assert parse_synced_lyrics(None) == []


def test_a_stamp_covering_two_shown_lines_is_shared_between_them() -> None:
    from app.services.lyric_timing import line_timings

    body = "Green, green\nfirst half of it\nsecond half\n\nGreen, green\nlast line"
    synced = "[00:10.00] Green, green\n[00:12.00] first half of it, second half\n[00:20.00] Green, green\n[00:22.00] last line"
    assert line_timings(body, synced) == [
        (10_000, "Green, green"),
        (12_000, "first half of it"),
        (12_000 + 8_000 * 13 // 23, "second half"),
        (20_000, "Green, green"),
        (22_000, "last line"),
    ]


def test_lines_that_match_nothing_shown_are_left_as_they_are() -> None:
    from app.services.lyric_timing import line_timings

    assert line_timings("one\ntwo", "[00:01.00] something else") == [(1000, "something else")]
    assert line_timings(None, "[00:01.00] one") == [(1000, "one")]
