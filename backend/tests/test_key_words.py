from app.services.key_words import pick_key_words


LYRICS = """Quiero bailar contigo esta noche
Quiero cantar, quiero soñar
La noche es larga y el corazón late

El corazón no sabe mentir"""

KINDS = {
    "quiero": "verb",
    "bailar": "verb",
    "noche": "noun",
    "cantar": "verb",
    "corazón": "noun",
    "larga": "adjective",
    "esta": "function",
    "contigo": "pronoun",
}


def words(picked):
    return [key.word for key in picked]


def test_most_sung_words_come_first():
    picked = pick_key_words(LYRICS, "es", set(), KINDS)
    assert words(picked)[:3] == ["Quiero", "noche", "corazón"]


def test_words_with_a_card_and_linking_words_are_left_out():
    picked = words(pick_key_words(LYRICS, "es", {"quiero"}, KINDS))
    assert "Quiero" not in picked
    assert "esta" not in picked and "contigo" not in picked


def test_the_first_line_a_word_is_sung_in_goes_with_it():
    picked = {key.word: key.line for key in pick_key_words(LYRICS, "es", set(), KINDS)}
    assert picked["noche"] == "Quiero bailar contigo esta noche"


def test_unclassed_words_need_some_length_and_come_last():
    picked = words(pick_key_words(LYRICS, "es", set(), KINDS))
    assert "soñar" in picked and "sabe" not in picked
    assert picked.index("soñar") > picked.index("larga")


def test_the_limit_is_kept():
    assert len(pick_key_words(LYRICS, "es", set(), KINDS, limit=2)) == 2


def test_japanese_picks_content_words_as_sung():
    picked = words(pick_key_words("夢を見ていた\n夢の中で君と歩く", "ja", set()))
    assert picked[0] == "夢"
    assert "を" not in picked and "の" not in picked


def test_japanese_card_for_the_dictionary_form_counts():
    picked = words(pick_key_words("夢を見ていた", "ja", {"夢"}))
    assert "夢" not in picked


def test_a_sung_form_is_looked_up_by_its_dictionary_form():
    from app.services.flashcard_generation import sung_word_base

    line = "ねぇ どっかに置いてきたような"
    assert sung_word_base("置いて", line) == "置く"
    assert sung_word_base("どっか", line) is None
