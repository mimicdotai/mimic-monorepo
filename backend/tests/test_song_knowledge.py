from app.services.song_knowledge import count_known, song_words


def test_spanish_song_counts_each_meaningful_word_once() -> None:
    words = song_words("Siempre me importa\nLa historia, siempre", "es")
    assert words == frozenset({frozenset({"siempre"}), frozenset({"importa"}), frozenset({"historia"})})
    assert count_known(words, {"siempre", "historia"}) == 2
    assert count_known(words, set()) == 0


def test_japanese_word_is_known_by_sung_or_dictionary_form() -> None:
    words = song_words("静かな夜に君を思っている", "ja")
    spellings = set().union(*words)
    assert "夜" in spellings and "君" in spellings
    assert "を" not in spellings and "に" not in spellings  # particles are not vocabulary
    assert "思う" in spellings and "思っている" in spellings
    total = len(words)
    assert count_known(words, {"思う"}) == 1  # a card for the dictionary form counts
    assert count_known(words, {"思っている"}) == 1
    assert count_known(words, {"夜", "君", "思う"}) == 3
    assert total >= 4


def test_empty_lyrics_have_no_words() -> None:
    assert song_words("", "es") == frozenset()
    assert song_words("", "ja") == frozenset()
