from app.services.word_alignment import (
    MarkedTranslation,
    locate_span,
    mark_line,
    parse_marked,
    project_spans,
)
from app.services.word_match import find_phrase_matches, has_content_word


def shown_parts(marked: MarkedTranslation, shown: str) -> list[str]:
    return [shown[item["start"] : item["end"]] for item in project_spans(marked, shown)]


def test_locate_span_uses_the_text_before_to_pick_a_repeated_word() -> None:
    line = "la la la vie"
    assert locate_span(line, "la") == (0, 2)
    assert locate_span(line, "la", prefix="la ") == (3, 5)
    assert locate_span(line, "la", prefix="la la ") == (6, 8)
    assert locate_span("夢を語り合ったね", "語り合った", prefix="夢を") == (2, 7)


def test_locate_span_ignores_spacing_differences() -> None:
    # The app may send the raw line's spacing while the line itself was tidied.
    assert locate_span("sous la pluie", "la  pluie", prefix="  sous  ") == (5, 13)


def test_locate_span_falls_back_to_a_plain_search_when_the_text_before_is_wrong() -> None:
    assert locate_span("Non ho un soldo", "soldo", prefix="something else entirely") == (10, 15)
    assert locate_span("Non ho un soldo", "tasca", prefix="Non ") is None


def test_mark_line_escapes_xml_and_parse_marked_restores_it() -> None:
    line = "Tom & <Jerry> run"
    marked = mark_line(line, 6, 13)
    assert marked == "Tom &amp; <m>&lt;Jerry&gt;</m> run"
    parsed = parse_marked(marked)
    assert parsed.text == line
    assert [parsed.text[start:end] for start, end in parsed.spans] == ["<Jerry>"]


def test_parse_marked_trims_spaces_and_punctuation_from_the_marks() -> None:
    parsed = parse_marked(" I walk alone through<m> the night,</m> thinking of you ")
    assert parsed.text == "I walk alone through the night, thinking of you"
    assert [parsed.text[start:end] for start, end in parsed.spans] == ["the night"]
    assert parse_marked("Betting My Luck on Fate").spans == ()
    assert parse_marked("Betting <m></m>My Luck").spans == ()


def test_identical_wording_uses_the_marked_characters_directly() -> None:
    marked = parse_marked("<m>Holding</m> Hope for the Future <m>Close</m> to My Heart")
    assert shown_parts(marked, "Holding hope for the future close to my heart") == ["Holding", "close"]
    marked = parse_marked("The sunset sky envelops <m>the two of them</m>")
    assert shown_parts(marked, "The sunset sky envelops the two of them") == ["the two of them"]


def test_different_wording_only_points_at_words_that_are_shown() -> None:
    shown = "I don't have a penny left in my pocket"
    assert shown_parts(parse_marked("I don't have a <m>penny</m> to my name"), shown) == ["penny"]
    # "my name" is not in what the user sees, so nothing is underlined.
    assert shown_parts(parse_marked("I don't have a penny to <m>my name</m>"), shown) == []
    # Small words alone would be found somewhere by accident.
    assert shown_parts(parse_marked("Not a penny <m>in</m> sight"), shown) == []


def test_different_wording_accepts_another_form_of_the_same_word() -> None:
    marked = parse_marked("We were <m>walking</m> home")
    assert shown_parts(marked, "I walk alone at night") == ["walk"]


def test_a_repeated_word_is_matched_near_where_it_was_marked() -> None:
    marked = parse_marked("Rain on me, the <m>rain</m> keeps falling down")
    assert project_spans(marked, "Rain upon me, the rain keeps on falling") == [{"start": 18, "end": 22}]


def test_phrase_matching_needs_every_meaningful_word() -> None:
    assert find_phrase_matches("A train whistle echoes", "the train whistles") != []
    assert find_phrase_matches("A train passes", "train whistle") == []
    assert has_content_word("the night") and not has_content_word("of the")


def refined(shown: str, marked_text: str, glosses: list[str]) -> list[str]:
    from app.services.word_alignment import refine_word_spans

    aligned = project_spans(parse_marked(marked_text), shown)
    return [shown[item["start"] : item["end"]] for item in refine_word_spans(aligned, shown, glosses)]


def test_a_mark_that_runs_past_a_comma_is_cut_back_to_the_confirmed_part() -> None:
    shown = "We talked about our dreams, didn't we?"
    assert refined(shown, "We talked about <m>our dreams, didn't we?</m>", ["dream", "hope, wish"]) == ["our dreams"]


def test_the_dictionary_picks_between_two_marks() -> None:
    shown = "That day, too, I was with you under the railroad bridge"
    marked = "That day, too, <m>I was</m> with <m>you</m> under the railroad bridge"
    assert refined(shown, marked, ["you", "buddy", "pal"]) == ["you"]


def test_a_lone_small_word_needs_the_dictionary_to_agree() -> None:
    shown = "I don't have a penny to my name"
    assert refined(shown, "<m>I</m> don't have a penny to my name", ["more", "plus"]) == []
    shown = "That day, too, I was with you"
    assert refined(shown, "<m>That</m> day, too, I was with you", ["that", "those", "the"]) == ["That"]


def test_a_single_unconfirmed_mark_is_kept_when_the_dictionary_finds_nothing() -> None:
    shown = "A train whistle echoes poignantly in the distance"
    marked = "A train whistle echoes poignantly <m>in the distance</m>"
    assert refined(shown, marked, ["far", "distant", "far away"]) == ["in the distance"]


def test_the_dictionary_wins_when_the_mark_points_somewhere_else() -> None:
    shown = "I was with you under the bridge"
    assert refined(shown, "<m>I was with</m> you under the bridge", ["you", "buddy"]) == []
    assert refined(shown, "I was <m>with</m> you under the bridge", ["bridge", "railway bridge"]) == ["bridge"]


def test_a_mark_that_starts_inside_a_word_drops_the_fragment() -> None:
    parsed = parse_marked("I<m>'ll bail</m> in a heartbeat")
    assert [parsed.text[start:end] for start, end in parsed.spans] == ["bail"]
    parsed = parse_marked("We <m>trav</m>el far")
    assert [parsed.text[start:end] for start, end in parsed.spans] == ["travel"]


def test_a_pronoun_with_a_helper_verb_is_not_a_meaning() -> None:
    shown = "I'd really like to give it to you in person."
    assert refined(shown, "<m>I'd</m> really like to give it to you in person.", ["to think", "to consider"]) == []
    assert not has_content_word("I’ll") and has_content_word("don't")
