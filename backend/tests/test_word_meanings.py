import asyncio

from app.services import flashcard_generation, word_meanings
from app.services.dictionary import WordEntry
from app.services.word_meanings import is_form_pointer, plausible_base


def test_a_pointer_to_another_form_is_no_meaning() -> None:
    assert is_form_pointer("해체 (haeche, “informal”) present tense form of 있다 (itda, “to exist”)")
    assert is_form_pointer("plural of chat")
    assert is_form_pointer("inflection of laisser; leash")
    assert not is_form_pointer("to stay, remain in a location")
    assert not is_form_pointer("leash; inflection of laisser")
    assert not is_form_pointer(None)


def test_only_a_dictionary_form_of_the_same_word_is_kept() -> None:
    assert plausible_base("있어", "있다") == "있다"
    assert plausible_base("자라고", "자라다") == "자라다"
    assert plausible_base("있다", "있다") is None
    assert plausible_base("suis", "être") is None
    assert plausible_base("있어", "to exist") is None
    assert plausible_base("있어", "") is None


def _card(monkeypatch, *, entry, said, model, selected="있어", line="여전히 자라고 있어", language="ko"):
    asked = []

    async def lookup(word, _language):
        return entry

    async def in_line(word, _line, _language):
        return said

    async def whole(text, _language):
        return "It's still growing"

    async def same(word, _language):
        return word

    async def from_model(**kwargs):
        asked.append(kwargs)
        return model

    monkeypatch.setattr(flashcard_generation, "lookup_word", lookup)
    monkeypatch.setattr(flashcard_generation, "word_in_line", in_line)
    monkeypatch.setattr(flashcard_generation, "translate_text", whole)
    monkeypatch.setattr(flashcard_generation, "base_form", same)
    monkeypatch.setattr(flashcard_generation, "generate_word_entry", from_model)
    monkeypatch.setattr(word_meanings, "ai_meanings_enabled", lambda language: language != "ja")
    content = asyncio.run(
        flashcard_generation._dictionary_flashcard_content(
            selection_type="word", selected_text=selected, context_line=line, language=language
        )
    )
    return content, asked


def test_a_conjugated_verb_gets_its_dictionary_form_and_meaning_from_the_model(monkeypatch) -> None:
    pointer = WordEntry(meaning="present tense form of 있다", glosses=("present tense form of 있다",))
    content, asked = _card(
        monkeypatch, entry=pointer, said="It is", model={"base": "있다", "meaning": "to be, to exist"}
    )
    assert (content["front_word"], content["meaning"]) == ("있다", "to be, to exist")
    assert asked[0]["dictionary"] == "present tense form of 있다"


def test_the_model_is_asked_when_the_dictionary_disagrees_with_the_line(monkeypatch) -> None:
    wrong = WordEntry(meaning="10; ruler", glosses=("10", "ruler"))
    content, asked = _card(
        monkeypatch, entry=wrong, said="growing", model={"base": "자라다", "meaning": "to grow"}, selected="자라고"
    )
    assert (content["front_word"], content["meaning"]) == ("자라다", "to grow")
    assert len(asked) == 1


def test_a_dictionary_meaning_the_line_agrees_with_is_kept(monkeypatch) -> None:
    right = WordEntry(meaning="romance; romanticism", glosses=("romance", "romanticism"))
    content, asked = _card(
        monkeypatch, entry=right, said="romance", model={"base": "", "meaning": "wrong"}, selected="낭만"
    )
    assert content["meaning"] == "romance"
    assert asked == []


def test_the_dictionary_card_stands_when_the_model_cannot_say(monkeypatch) -> None:
    content, asked = _card(monkeypatch, entry=None, said="It is", model=None)
    assert (content["front_word"], content["meaning"]) == ("있어", "It is")
    assert len(asked) == 1


def test_only_a_known_word_class_is_kept_from_the_model() -> None:
    from app.services.openai_client import _clean_entry

    assert _clean_entry({"base": "ir", "meaning": "to go", "kind": "Verb"})["kind"] == "verb"
    assert _clean_entry({"base": "", "meaning": "already", "kind": "particle thing"})["kind"] == ""
    assert _clean_entry({"base": "", "meaning": "already"})["kind"] == ""
