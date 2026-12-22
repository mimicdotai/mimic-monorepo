"""What the checks say about a meaning a card would show."""

from app.services import meaning_checks as checks
from app.services.dictionary import WordEntry


def test_a_plain_meaning_has_nothing_wrong():
    for meaning in ("to eat", "house; home", "piece of cake", "glass of water", "all; both; entirely", "the moon"):
        assert checks.meaning_problems(meaning) == [], meaning


def test_a_pointer_at_another_form_is_named():
    for meaning in (
        "plural of chat",
        "third-person singular present indicative of être",
        "feminine singular of beau",
        "genitive singular of дом (dom)",
        "inflection of ser:",
        "alternative spelling of naïf",
    ):
        assert checks.FORM_POINTER in checks.meaning_problems(meaning), meaning


def test_a_letter_of_the_alphabet_is_named():
    for meaning in (
        "The first letter of the Spanish alphabet, written in the Latin script.",
        "The name of the Latin-script letter A/a.",
        "A Hangul syllabic block made up of ㅇ and ㅣ.",
    ):
        assert checks.LETTER in checks.meaning_problems(meaning), meaning


def test_a_note_for_editors_is_named():
    meaning = "This term needs a translation to English. Please help out and add a translation, then remove the text {{rfdef}}."
    assert checks.EDITOR_NOTE in checks.meaning_problems(meaning)


def test_a_line_that_sends_the_reader_on_is_named():
    for meaning in ("see -는 (-neun)", "see 가다 (gada), -어 (-eo)", "see -ci", "see kaum non (“groups that would not work with them”)"):
        assert checks.SEE_ANOTHER in checks.meaning_problems(meaning), meaning
        assert checks.serious(checks.meaning_problems(meaning)), meaning
    for meaning in ("see you later", "see, look", "to see; to look at", "seesaw"):
        assert checks.SEE_ANOTHER not in checks.meaning_problems(meaning), meaning


def test_labels_and_old_senses_are_told_apart():
    assert checks.meaning_problems("(transitive) to eat") == [checks.LABEL]
    assert checks.meaning_problems("(obsolete) to eat") == [checks.OLD_SENSE]
    # A bracket that is part of the meaning is no label.
    assert checks.meaning_problems("bank (of a river)") == []


def test_only_the_first_sense_is_judged():
    assert checks.meaning_problems("house; plural of chat") == []


def test_a_missing_word_and_an_empty_meaning():
    assert checks.entry_problems("mot", "fr", None) == [checks.NO_ENTRY]
    assert checks.meaning_problems("  ") == [checks.NO_MEANING]


def test_a_kana_word_answered_with_a_kanji_word_is_named():
    beside = WordEntry(meaning="near; beside", dictionary_form="そば", reading="そば", kana_word=True)
    buckwheat = WordEntry(meaning="buckwheat", dictionary_form="蕎麦", reading="そば", alternatives=(beside,))
    assert checks.OTHER_WORD in checks.entry_problems("そば", "ja", buckwheat)
    assert checks.OTHER_WORD not in checks.entry_problems("蕎麦", "ja", buckwheat)
