from app.services.word_types import (
    lookup_titles,
    lyric_word_keys,
    parse_word_class,
    parse_word_ease,
    word_key,
)


def test_words_are_keyed_without_punctuation_or_case() -> None:
    assert word_key("¡Hola,") == "hola"
    assert word_key("amigas,") == "amigas"
    assert word_key("l'amour") == "l'amour"
    assert word_key("...") == ""
    assert lyric_word_keys("Hola, hola amigo\n¿Qué tal? 123") == ["hola", "amigo", "qué", "tal"]


def test_titles_cover_apostrophes_german_capitals_and_korean_particles() -> None:
    assert lookup_titles("l'amour", "fr") == ["l'amour", "amour"]
    assert lookup_titles("haus", "de") == ["haus", "Haus"]
    assert lookup_titles("사랑을", "ko")[:2] == ["사랑을", "사랑"]
    assert lookup_titles("casa", "es") == ["casa"]


PAGE = """==English==
===Noun===
# something

==Spanish==
===Etymology===
===Noun===
# the letter d
===Preposition===
# of

==French==
===Verb===
# to go
"""


def test_class_comes_from_the_right_language_and_prefers_linking_words() -> None:
    assert parse_word_class(PAGE, "es") == "function"  # "de": a preposition far more than a noun
    assert parse_word_class(PAGE, "fr") == "verb"
    assert parse_word_class(PAGE, "it") is None
    assert parse_word_class("==Spanish==\n===Adverb===\n===Noun===\n===Adjective===\n", "es") == "adverb"
    assert parse_word_class("==Spanish==\n====Noun====\n===Pronoun===\n", "es") == "pronoun"
    assert parse_word_class("==Spanish==\n===Numeral===\n", "es") is None
    assert parse_word_class("==Norwegian Bokmål==\n===Noun===\n", "no") == "noun"


def test_german_nouns_are_looked_up_under_their_capital() -> None:
    from app.services.word_types import capitalised_inside_lines

    lyrics = "Ich liebe das schöne Haus\nUnd die Musik spielt"
    assert capitalised_inside_lines(lyrics) == {"haus", "musik"}
    assert lookup_titles("haus", "de", capital_first=True) == ["Haus", "haus"]
    assert lookup_titles("haus", "es", capital_first=True) == ["haus"]


def test_an_adverb_that_can_also_join_clauses_stays_an_adverb() -> None:
    assert parse_word_class("==Spanish==\n===Adverb===\n===Conjunction===\n", "es") == "adverb"  # ya
    assert parse_word_class("==Spanish==\n===Conjunction===\n===Pronoun===\n", "es") == "function"  # que
    assert parse_word_class("==Spanish==\n===Pronoun===\n===Article===\n", "es") == "function"  # lo
    assert parse_word_class("==Spanish==\n===Pronoun===\n", "es") == "pronoun"  # se


def test_a_participle_is_classed_as_a_verb():
    from app.services.word_types import parse_word_class

    page = "==Russian==\n\n===Pronunciation===\n\n===Participle===\n{{ru-participle}}\n"
    assert parse_word_class(page, "ru") == "verb"


def test_russian_words_without_a_page_are_classed_by_their_ending():
    from app.services.word_types import guess_by_ending

    assert guess_by_ending("ослепительных", "ru") == "adjective"
    assert guess_by_ending("звёздная", "ru") == "adjective"
    assert guess_by_ending("мягкое", "ru") == "adjective"
    assert guess_by_ending("возвращаться", "ru") == "verb"
    assert guess_by_ending("говорить", "ru") == "verb"
    # Short words and other languages are left alone.
    assert guess_by_ending("его", "ru") is None
    assert guess_by_ending("снегом", "ru") is None
    assert guess_by_ending("hablando", "es") is None


def test_a_word_is_rated_by_how_plain_its_dictionary_entry_is() -> None:
    plain = "==Dutch==\n===Noun===\n# house\n#: example\n#* quotation\n## a narrower sense\n"
    assert parse_word_ease(plain, "nl") == "clear"
    two_classes = "==Dutch==\n===Noun===\n# a\n===Verb===\n# b\n"
    assert parse_word_ease(two_classes, "nl") == "several"
    many_meanings = "==Dutch==\n===Noun===\n# a\n# b\n# c\n# d\n"
    assert parse_word_ease(many_meanings, "nl") == "several"
    # Another language's entry on the same page does not count.
    assert parse_word_ease("==Spanish==\n===Noun===\n# a\n", "nl") is None


def test_a_japanese_word_is_rated_from_its_own_page_or_the_one_it_points_at() -> None:
    from app.services.word_types import japanese_word_keys, parse_japanese_ease

    plain = "==Japanese==\n===Kanji===\n{{ja-kanji}}\n# reading\n# reading\n# reading\n# reading\n===Noun===\n# [[night]]\n"
    assert parse_japanese_ease(plain) == ("clear", [])
    many = "==Japanese==\n===Verb===\n# a\n# b\n#: example\n# c\n# d\n# e\n# f\n"
    assert parse_japanese_ease(many) == ("several", [])
    # A kana page that only points at one spelling has no rating of its own.
    assert parse_japanese_ease("==Japanese==\n{{ja-see|為る}}\n") == (None, ["為る"])
    # One that stands for several different words is not a plain look-up.
    assert parse_japanese_ease("==Japanese==\n{{ja-see|掛ける|欠ける|駆ける}}\n")[0] == "several"
    assert parse_japanese_ease("==Chinese==\n===Noun===\n# a\n") == (None, [])

    # Words are keyed by dictionary form, and words in Latin letters are left alone.
    keys = japanese_word_keys("君を思っている\nBaby 夜")
    assert "思う" in keys and "君" in keys and "夜" in keys
    assert "Baby" not in keys and "思っている" not in keys
