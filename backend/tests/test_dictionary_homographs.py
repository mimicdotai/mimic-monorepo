from app.services.dictionary import entry_for_line, first_sense, parse_jisho

SOBA = {
    "data": [
        {
            "japanese": [{"word": "蕎麦", "reading": "そば"}],
            "senses": [
                {"english_definitions": ["buckwheat (Fagopyrum esculentum)"]},
                {"english_definitions": ["soba", "Japanese buckwheat noodles"]},
            ],
        },
        {
            "japanese": [{"word": "側", "reading": "そば"}, {"word": "傍", "reading": "そば"}],
            "senses": [
                {"english_definitions": ["(place) near by", "(place) close by", "the side (of something)", "beside"]},
                {"english_definitions": ["as soon as", "right after"]},
            ],
        },
        {
            "japanese": [{"word": "そば粉", "reading": "そばこ"}],
            "senses": [{"english_definitions": ["buckwheat flour"]}],
        },
    ]
}


def test_words_written_the_same_are_kept_as_alternatives():
    entry = parse_jisho(SOBA, "そば")
    assert entry.dictionary_form == "蕎麦"
    assert [other.dictionary_form for other in entry.alternatives] == ["側"]
    # Without the word there is nothing to compare with: the first entry alone, as before.
    assert parse_jisho(SOBA).alternatives == ()


def test_the_line_says_which_word_was_sung():
    entry = parse_jisho(SOBA, "そば")
    beside = entry_for_line(entry, "side", "Like the dawn, I want to be by your side")
    assert beside.dictionary_form == "側"
    # No mark on the word: the whole translated line decides.
    assert entry_for_line(entry, None, "Like the dawn, I want to be by your side").dictionary_form == "側"
    assert entry_for_line(entry, None, "We ate buckwheat noodles").dictionary_form == "蕎麦"
    # A line that agrees with neither keeps the first entry.
    assert entry_for_line(entry, None, "The sky is blue").dictionary_form == "蕎麦"


def test_a_latin_species_name_is_left_out_of_a_meaning():
    assert first_sense("buckwheat (Fagopyrum esculentum); soba") == "buckwheat"
    assert first_sense("bank (of a river)") == "bank (of a river)"
