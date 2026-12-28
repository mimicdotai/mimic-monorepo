from app.services import japanese_dictionary as own
from app.services.dictionary import _own_japanese, parse_jisho


def _first(word: str):
    return parse_jisho(own.search(word), word)


def test_a_word_is_found_by_its_kanji_and_by_its_reading() -> None:
    for asked in ("来る", "くる"):
        entry = _first(asked)
        assert (entry.dictionary_form, entry.reading) == ("来る", "くる")
        assert entry.meaning.startswith("to come")
        assert "verb" in entry.kinds


def test_everyday_words_come_before_rare_words_read_the_same() -> None:
    assert _first("する").meaning.startswith("to do")
    assert _first("いる").meaning.startswith("to be")
    assert _first("きく").dictionary_form == "聞く"
    assert _first("きみ").dictionary_form == "君"
    assert _first("すき").dictionary_form == "好き"


def test_a_particle_asked_for_in_kana_is_the_particle_with_the_others_kept() -> None:
    entry = _first("は")
    assert entry.kinds == ("particle",) and entry.kana_word
    assert any(other.dictionary_form == "歯" for other in entry.alternatives)


def test_a_rare_kanji_spelling_is_not_shown_as_the_word() -> None:
    assert _first("の").dictionary_form == "の"
    assert _first("きれい").dictionary_form == "綺麗"  # its usual spelling, though often kana


def test_a_word_normally_written_in_kana_is_marked() -> None:
    assert _first("きれい").kana_word is False or _first("きれい").dictionary_form == "綺麗"
    assert _first("する").kana_word is True


def test_what_is_not_a_dictionary_form_is_left_to_jisho() -> None:
    assert own.search("食べました") is None
    assert own.search("zzzz") is None
    assert _own_japanese("食べました") is None


def test_the_entry_says_where_it_came_from() -> None:
    entry = _own_japanese("海")
    assert entry.source == "JMdict" and entry.reading == "うみ"
    assert all(other.source == "JMdict" for other in entry.alternatives)


def test_each_kanji_of_a_word_is_explained_once_and_in_order() -> None:
    found = own.kanji_in("欲しい首輪と首")
    assert [item["kanji"] for item in found] == ["欲", "首", "輪"]
    assert "desire" in found[0]["meanings"] or "longing" in found[0]["meanings"]
    assert found[0]["on"] == ["ヨク"] and found[0]["grade"] == 6 and found[0]["strokes"] == 11
    assert own.kanji_in("ひらがな only") == []
