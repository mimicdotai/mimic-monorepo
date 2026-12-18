import asyncio
from types import SimpleNamespace

from app.services import card_titles
from app.services.card_titles import retitle_old_cards, sung_as_titled
from app.services.flashcard_generation import with_line_note


def card(front: str, lyric: str, language: str = "ko"):
    return SimpleNamespace(front_word=front, example_lyric=lyric, language=language)


class FakeSession:
    def __init__(self, cards):
        self.cards = cards
        self.commits = 0

    async def execute(self, _statement):
        return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: self.cards))

    async def commit(self):
        self.commits += 1


def test_only_a_title_sung_in_the_cards_line_is_retitled() -> None:
    assert sung_as_titled(card("낭만을", "낭만을 찾아서"))
    assert sung_as_titled(card("낭만을", "그래, 낭만을!"))
    assert not sung_as_titled(card("낭만", "낭만을 찾아서"))  # typed by the user, or already done
    assert not sung_as_titled(card("낭만을 찾아서", "낭만을 찾아서"))


def test_older_cards_get_their_dictionary_form(monkeypatch) -> None:
    asked: list[tuple[list[str], str]] = []

    async def fake_base_forms(words, language):
        asked.append((words, language))
        return {"낭만을": "낭만", "신호등": "신호등", "evde": "ev"}

    monkeypatch.setattr(card_titles, "base_forms", fake_base_forms)
    cards = [
        card("낭만을", "낭만을 찾아서"),
        card("신호등", "신호등 바뀌었어"),
        card("evde", "evde kaldım", "tr"),
        card("내 이름", "내 이름"),
    ]
    session = FakeSession(cards)

    assert asyncio.run(retitle_old_cards(session)) == 2
    assert [c.front_word for c in cards] == ["낭만", "신호등", "ev", "내 이름"]
    assert session.commits == 1
    assert sorted(language for _, language in asked) == ["ko", "tr"]


def test_nothing_is_saved_when_no_card_changes(monkeypatch) -> None:
    async def fake_base_forms(words, language):
        return {word: word for word in words}

    monkeypatch.setattr(card_titles, "base_forms", fake_base_forms)
    session = FakeSession([card("신호등", "신호등 바뀌었어")])
    assert asyncio.run(retitle_old_cards(session)) == 0
    assert session.commits == 0


def test_the_line_note_is_added_beside_other_notes_and_replaces_an_older_one() -> None:
    assert with_line_note(None, "Slang for a mess.") == "In this line: Slang for a mess."
    assert with_line_note("Dictionary form: 置く", "Here it means to leave behind.") == (
        "Dictionary form: 置く\nIn this line: Here it means to leave behind."
    )
    assert with_line_note("In this line: old", "new") == "In this line: new"


def test_a_word_spelled_in_latin_letters_is_no_meaning(monkeypatch) -> None:
    from app.services.card_titles import repair_spelled_out_meanings
    from app.services.flashcard_generation import is_transliteration

    assert is_transliteration("Dogani", "도가니", "ko")
    assert is_transliteration("do-ga-ni", "도가니", "ko")
    assert not is_transliteration("crucible", "도가니", "ko")
    assert not is_transliteration("casa", "casa", "es")  # no other script to spell out

    async def fake_lookup(word, language):
        return SimpleNamespace(meaning="crucible") if word == "도가니" else None

    monkeypatch.setattr(card_titles, "lookup_word", fake_lookup)
    cards = [
        SimpleNamespace(front_word="도가니", meaning="Dogani", language="ko"),
        SimpleNamespace(front_word="신호등", meaning="The traffic light", language="ko"),
        SimpleNamespace(front_word="낭만", meaning="nangman", language="ko"),
    ]
    session = FakeSession(cards)
    assert asyncio.run(repair_spelled_out_meanings(session)) == 1
    assert [c.meaning for c in cards] == ["crucible", "The traffic light", "nangman"]


def test_the_note_does_not_repeat_its_own_label() -> None:
    from app.services.openai_client import clean_line_note

    assert clean_line_note("In this line, '도가니' means a state of chaos.") == "'도가니' means a state of chaos."
    assert clean_line_note("in this line:  slang for a mess.") == "Slang for a mess."
    assert clean_line_note("Slang for a mess.") == "Slang for a mess."
