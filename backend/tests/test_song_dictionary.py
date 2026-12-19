from app.services.song_dictionary import SongLyrics, build_dictionary


def song(track_id: str, body: str) -> SongLyrics:
    return SongLyrics(track_id, f"Song {track_id}", ["Artist"], body)


def test_words_in_the_most_songs_come_first_and_a_chorus_counts_once() -> None:
    songs = [
        song("a", "amore mio\namore mio\namore sempre\ncuore"),
        song("b", "il cuore batte\namore"),
        song("c", "il cuore"),
    ]
    kinds = {"amore": "noun", "cuore": "noun", "il": "function", "mio": "pronoun", "batte": "verb", "sempre": "adverb"}
    words = build_dictionary(songs, "it", kinds)

    assert [w.word for w in words[:2]] == ["cuore", "amore"]
    cuore, amore = words[0], words[1]
    assert (cuore.songs, cuore.lines) == (3, 3)
    assert (amore.songs, amore.lines) == (2, 3)  # the repeated line counts once
    assert amore.found["a"] == ["amore mio", "amore sempre"]
    assert {"il", "mio"}.isdisjoint(w.key for w in words)  # no linking words


def test_short_words_of_unknown_class_are_left_out() -> None:
    words = build_dictionary([song("a", "che bella luna")], "it", {})
    assert [w.key for w in words] == ["bella", "luna"]


def test_english_in_a_korean_song_is_left_out_and_particles_are_folded() -> None:
    songs = [song("a", "사랑 노래 (That's red, red)\n사랑을 말해"), song("b", "사랑이 끝나도")]
    words = build_dictionary(songs, "ko", {})
    love = next(w for w in words if w.key == "사랑")
    assert love.songs == 2 and love.lines == 3
    assert all(not w.key.isascii() for w in words)
    assert "사랑을" not in {w.key for w in words}


def test_usable_translation_drops_non_answers() -> None:
    from app.routers.dictionary import usable_translation

    assert usable_translation("Always", "selalu", "id") == "always"
    assert usable_translation("Selalu", "selalu", "id") is None
    assert usable_translation("Dogani", "도가니", "ko") is None
    assert usable_translation("", "hari", "id") is None
    assert usable_translation("I miss you.", "rindu", "id") == "I miss you"


def test_each_line_remembers_how_the_word_is_sung() -> None:
    songs = [SongLyrics("a", "A", ["x"], "Amore, mio\nnotte e amore")]
    amore = next(w for w in build_dictionary(songs, "it") if w.key == "amore")
    assert amore.sung == {"Amore, mio": "Amore", "notte e amore": "amore"}

    laughing = [SongLyrics("j", "J", ["y"], "寝転んで笑ってた")]
    warau = next(w for w in build_dictionary(laughing, "ja") if w.word == "笑う")
    assert warau.sung["寝転んで笑ってた"].startswith("笑っ")
