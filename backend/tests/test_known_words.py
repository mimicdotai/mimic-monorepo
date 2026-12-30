"""A word marked as known counts like a word with a card."""

from app.services.song_knowledge import count_known, song_words


def test_a_marked_word_counts_as_known_in_a_song():
    words = song_words("La casa es grande\nMi casa", "es")
    assert count_known(words, {"casa"}) == 1
    assert count_known(words, {"casa", "grande"}) == 2


def test_a_japanese_word_is_known_by_its_dictionary_form():
    words = song_words("忘れてしまった", "ja")
    assert count_known(words, {"忘れる"}) >= 1
