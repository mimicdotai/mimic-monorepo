from app.services.word_types import lookup_titles, lyric_word_keys, parse_word_class, word_key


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
