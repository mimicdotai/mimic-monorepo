"""Meanings checked by hand lead a common word's entry, and the dictionary's own stays beside it."""

import asyncio

import httpx
import pytest

from app.services import dictionary, meaning_checks
from app.services.chinese import lookup_chinese
from app.services.dictionary import CHECKED_BY_HAND, WordEntry, entry_for_line, with_fixed_meaning
from app.services.word_overrides import CHECKED_MEANINGS, checked_languages, checked_meanings, fixed_meaning
from tests.test_dictionary_reading import Pages, form_of, link, page


def test_a_checked_meaning_needs_no_dictionary() -> None:
    entry = with_fixed_meaning(None, "å", "no")
    assert entry.meaning == "to (before a verb)"
    assert (entry.source, entry.dictionary_form, entry.alternatives) == (CHECKED_BY_HAND, None, ())
    # Words are matched as they are written in a line, whatever their capitals.
    assert with_fixed_meaning(None, "Å", "no").meaning == entry.meaning
    # A word with nothing checked keeps the dictionary's answer, or its lack of one.
    plain = WordEntry(meaning="house")
    assert with_fixed_meaning(plain, "hus", "no") is plain
    assert with_fixed_meaning(None, "hus", "no") is None
    assert fixed_meaning("å", "sv") is None


def test_the_dictionarys_own_answer_stays_for_the_line_to_choose() -> None:
    # "får": the dictionary says a sheep, then a form of "få", which it lists first as "few".
    pages = Pages(
        {
            "får": page("other", "Norwegian Bokmål", ("Noun", ["a " + link("sheep")]), ("Verb", [form_of("present of", "få", "nb")])),
            "få": page("other", "Norwegian Bokmål", ("Determiner", [link("few")]), ("Verb", ["to " + link("get")])),
        }
    )
    entry = asyncio.run(dictionary.lookup_entry(pages, "får", "no"))
    assert (entry.meaning, entry.dictionary_form, entry.form_of) == ("to get, receive", "få", "form of få")
    # "får" is a form of the verb: of what was checked for "få", "few" is not its meaning.
    assert [other.meaning for other in entry.alternatives] == ["a sheep", "to get, receive"]
    assert entry_for_line(entry, None, "A sheep in the field").meaning == "a sheep"
    assert entry_for_line(entry, "get", "I get a letter").meaning == "to get, receive"
    assert entry_for_line(entry, None, "Nothing to go by").meaning == "to get, receive"


def test_a_form_of_a_checked_word_takes_its_checked_meaning() -> None:
    # "skjedde" has nothing checked, but it is a form of "skje", which the dictionary opens as "a spoon".
    pages = Pages(
        {
            "skjedde": page("other", "Norwegian Bokmål", ("Verb", [form_of("past of", "skje", "nb")])),
            "skje": page("other", "Norwegian Bokmål", ("Noun", ["a " + link("spoon")])),
        }
    )
    entry = asyncio.run(dictionary.lookup_entry(pages, "skjedde", "no"))
    assert (entry.first_sense, entry.dictionary_form) == ("to happen", "skje")
    assert "a spoon" in entry.glosses  # still there for a line about a spoon


def test_a_checked_meaning_is_given_when_the_dictionary_cannot_be_reached(monkeypatch: pytest.MonkeyPatch) -> None:
    async def refused(self, url, **_):
        return httpx.Response(429, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx.AsyncClient, "get", refused)
    dictionary._cache.pop(("no", "å"), None)
    assert asyncio.run(dictionary.lookup_word("å", "no")).meaning == "to (before a verb)"
    # Not remembered: the dictionary's own senses are fetched once it answers again.
    assert ("no", "å") not in dictionary._cache
    assert asyncio.run(dictionary.lookup_word("hus", "no")) is None


def test_every_checked_meaning_is_fit_for_a_card() -> None:
    assert {"no", "ja", "zh"} <= set(checked_languages())
    for language in checked_languages():
        words = checked_meanings(language)
        assert words, language
        for word, (meaning, base) in words.items():
            where = f"{language} {word}"
            assert word == word.strip() and word, where
            if word != word.lower():
                # Only a German noun is listed with its capital, beside the word in small letters.
                assert language == "de" and word == word.capitalize() and word.lower() in words, where
            senses = meaning.split("; ")
            assert 1 <= len(senses) <= 4, where
            for sense in senses:
                assert sense == sense.strip() and sense, where
                assert len(sense) <= 40 and not sense.endswith("."), where
            assert meaning_checks.meaning_problems(meaning) == [], where
            # What is written reaches the card: a bracket of more than three words would
            # be dropped as a usage note, and "(Ukrainian currency)" as a Latin name.
            assert dictionary.all_senses(meaning) == meaning, where
            if base is not None:
                assert base == base.strip() and base.lower() != word.lower(), where


def test_every_line_of_the_checked_meanings_is_read() -> None:
    # A line with a stray space for a tab, or the same word twice, would be lost without a sound.
    for path in sorted(CHECKED_MEANINGS.glob("*.tsv")):
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]
        words = [line.split("\t")[0] for line in lines]
        assert len(words) == len(set(words)), f"{path.name}: a word is listed twice"
        assert len(checked_meanings(path.stem)) == len(lines), path.name
        for line in lines:
            assert 2 <= len(line.split("\t")) <= 3, f"{path.name}: {line!r}"


def test_chinese_words_the_sweep_found_wrong() -> None:
    # 当 was "dong", the sound of a bell listed before the word; 老 opened with a long note
    # on its use before surnames; 也 carried its label.
    assert lookup_chinese("当").first_sense == "to be"
    assert with_fixed_meaning(lookup_chinese("老"), "老", "zh").first_sense == "old"
    assert lookup_chinese("也").first_sense == "also"
    # A word that is only a sound keeps its meaning.
    assert lookup_chinese("咚").first_sense.startswith("boom")
    # A sense is not followed by the measure word its noun takes: "world (CL:個)".
    assert lookup_chinese("世界").first_sense == "world"


def test_chinese_in_traditional_characters_gets_the_same_checked_meaning() -> None:
    for simplified, traditional in (("这样", "這樣"), ("们", "們"), ("会", "會"), ("后", "後")):
        checked = with_fixed_meaning(lookup_chinese(simplified), simplified, "zh")
        assert checked.source == CHECKED_BY_HAND
        assert with_fixed_meaning(lookup_chinese(traditional), traditional, "zh").meaning == checked.meaning
    # 被 was "quilt", 后 "empress", 里 "lining", 很 "(adverb of degree)".
    assert with_fixed_meaning(lookup_chinese("被"), "被", "zh").first_sense == "by (marks the passive)"
    assert with_fixed_meaning(lookup_chinese("很"), "很", "zh").first_sense == "very"
    # The dictionary's own senses stay beside it for the line to choose.
    quilt = with_fixed_meaning(lookup_chinese("被"), "被", "zh")
    assert entry_for_line(quilt, None, "A warm quilt on the bed").first_sense == "quilt"


def test_a_checked_japanese_meaning_is_not_undone_by_the_kind_of_word() -> None:
    # くれる: the dictionary's first entry is 暮れる (to get dark); 呉れる is written in kana.
    from app.services.dictionary import entry_for_kind, parse_jisho

    answer = {
        "data": [
            {
                "japanese": [{"word": "暮れる", "reading": "くれる"}],
                "senses": [{"english_definitions": ["to get dark"], "parts_of_speech": ["Ichidan verb"]}],
            },
            {
                "japanese": [{"word": "呉れる", "reading": "くれる"}],
                "senses": [{"english_definitions": ["to give"], "parts_of_speech": ["Ichidan verb"]}],
            },
        ]
    }
    entry = with_fixed_meaning(parse_jisho(answer, "くれる"), "くれる", "ja")
    assert entry_for_kind(entry, "verb").first_sense == "to give (to me)"
    assert [other.dictionary_form for other in entry.alternatives] == ["暮れる", "呉れる"]
    assert entry_for_line(entry, None, "The day is getting dark").dictionary_form == "暮れる"
    # Written in kanji it is that word, with nothing checked.
    assert with_fixed_meaning(parse_jisho(answer, "暮れる"), "暮れる", "ja").first_sense == "to get dark"


def test_a_word_joined_to_its_article_takes_the_checked_meaning(monkeypatch: pytest.MonkeyPatch) -> None:
    # French "l'a" is looked up as "a", which the dictionary answers as a dialect word for "she".
    checked = {"a": ("to have", "avoir"), "amour": ("love", None), "est": ("to be", "être")}
    monkeypatch.setattr(dictionary, "fixed_meaning", lambda word, language: checked.get(word))
    pages = Pages(
        {
            "a": page("fr", "French", ("Pronoun", [link("she")])),
            "amour": page("fr", "French", ("Noun", [link("love") + ", affection"])),
            "c'est": page("fr", "French", ("Phrase", [link("it is")])),
            "est": page("fr", "French", ("Noun", [link("east")])),
        }
    )
    entry = asyncio.run(dictionary.lookup_entry(pages, "l’a", "fr"))
    assert (entry.meaning, entry.dictionary_form, entry.source) == ("to have", "avoir", CHECKED_BY_HAND)
    assert [other.meaning for other in entry.alternatives] == ["she"]
    # Found under "amour": that is its dictionary form, as it is without a checked meaning.
    entry = asyncio.run(dictionary.lookup_entry(pages, "l'amour", "fr"))
    assert (entry.meaning, entry.dictionary_form) == ("love", "amour")
    # A joined word with a page of its own keeps what that page says.
    entry = asyncio.run(dictionary.lookup_entry(pages, "c'est", "fr"))
    assert (entry.meaning, entry.dictionary_form) == ("it is", None)


def test_a_form_of_a_checked_form_is_given_the_word_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    # French "partie" is the feminine of "parti", which is checked as a form of "partir".
    checked = {"parti": ("to leave, to go away", "partir")}
    monkeypatch.setattr(dictionary, "fixed_meaning", lambda word, language: checked.get(word))
    pages = Pages(
        {
            "partie": page("fr", "French", ("Participle", [form_of("feminine singular of", "parti", "fr")])),
            "parti": page("fr", "French", ("Noun", [link("party")]), ("Participle", [form_of("past participle of", "partir", "fr")])),
        }
    )
    entry = asyncio.run(dictionary.lookup_entry(pages, "partie", "fr"))
    assert (entry.meaning, entry.dictionary_form, entry.form_of) == ("to leave, to go away", "partir", "form of partir")


def test_a_form_of_the_noun_does_not_take_what_was_checked_for_the_verb_form(monkeypatch: pytest.MonkeyPatch) -> None:
    # Dutch "kan" is checked as a form of "kunnen" (can), and is a jug as well, which is
    # also called a can. "kannen" are jugs: the English word the two share says nothing.
    checked = {"kan": ("can, to be able to", "kunnen")}
    monkeypatch.setattr(dictionary, "fixed_meaning", lambda word, language: checked.get(word))
    kan = page(
        "nl",
        "Dutch",
        ("Noun", [link("jug"), link("can") + " (cylindrical vessel)"]),
        ("Verb", [form_of("first-person singular present indicative of", "kunnen", "nl")]),
    )
    pages = Pages({"kannen": page("nl", "Dutch", ("Noun", [form_of("plural of", "kan", "nl")])), "kan": kan})
    entry = asyncio.run(dictionary.lookup_entry(pages, "kannen", "nl"))
    assert (entry.first_sense, entry.dictionary_form) == ("jug", "kan")
    # The word itself keeps its checked meaning.
    entry = asyncio.run(dictionary.lookup_entry(Pages({"kan": kan}), "kan", "nl"))
    assert (entry.first_sense, entry.dictionary_form) == ("can, to be able to", "kunnen")


def test_a_curly_apostrophe_is_an_apostrophe(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services import word_overrides

    monkeypatch.setattr(word_overrides, "checked_meanings", lambda language: {"quelqu'un": ("someone, somebody", None)})
    assert fixed_meaning("Quelqu’un", "fr") == ("someone, somebody", None)


def test_a_german_noun_is_listed_with_its_capital(monkeypatch) -> None:
    from app.services import word_overrides

    known = {"weg": ("away, gone; way, path", None), "Weg": ("way, path; away, gone", None), "zeit": ("time", None)}
    monkeypatch.setattr(word_overrides, "checked_meanings", lambda language: known if language == "de" else {})
    assert fixed_meaning("Weg", "de") == ("way, path; away, gone", None)
    assert fixed_meaning("weg", "de") == ("away, gone; way, path", None)
    assert fixed_meaning("WEG", "de") == ("away, gone; way, path", None)  # shouted, not a noun
    assert fixed_meaning("Zeit", "de") == ("time", None)  # one line serves both where they agree
    assert fixed_meaning("Weg", "nl") is None
