"""A Japanese card is read as the word on it, not as its dictionary form."""

from app.services.readings import reading_fits, reading_for_card


def test_a_dictionary_forms_reading_does_not_fit_the_word_as_sung():
    assert reading_fits("忘れて", "わすれて")
    assert not reading_fits("忘れて", "わすれる")
    assert reading_fits("今日", "きょう")
    assert not reading_fits("行って", "いく")


def test_a_conjugated_word_gets_its_own_reading():
    assert reading_for_card("忘れて", "わすれる", "ja") == "わすれて"
    assert reading_for_card("来て", "くる", "ja") == "きて"
    assert reading_for_card("笑ってた", "わらう", "ja") == "わらってた"
    assert reading_for_card("食べました", "たべる", "ja") == "たべました"


def test_a_reading_that_is_the_words_own_is_kept():
    # No reader could tell きょう from こんにち: the dictionary's choice for the line stays.
    assert reading_for_card("今日", "きょう", "ja") == "きょう"
    assert reading_for_card("欲しい", "ほしい", "ja") == "ほしい"


def test_other_words_are_left_alone():
    assert reading_for_card("とても", "とても", "ja") == "とても"
    assert reading_for_card("你好", "nǐ hǎo", "zh") == "nǐ hǎo"
    assert reading_for_card("casa", None, "es") is None
