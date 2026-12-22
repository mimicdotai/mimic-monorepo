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

    from app.services import flashcard_generation

    async def fake_lookup(word, language):
        return SimpleNamespace(meaning="crucible") if word == "도가니" else None

    async def no_model(**_):
        return None

    monkeypatch.setattr(flashcard_generation, "lookup_word", fake_lookup)
    monkeypatch.setattr(flashcard_generation, "generate_word_meaning", no_model)
    flashcard_generation._rescued.clear()
    cards = [
        SimpleNamespace(front_word="도가니", meaning="Dogani", language="ko", example_lyric="도가니 사리기"),
        SimpleNamespace(front_word="신호등", meaning="The traffic light", language="ko", example_lyric="신호등"),
        SimpleNamespace(front_word="낭만", meaning="nangman", language="ko", example_lyric="낭만을"),
    ]
    session = FakeSession(cards)
    assert asyncio.run(repair_spelled_out_meanings(session)) == 1
    assert [c.meaning for c in cards] == ["crucible", "The traffic light", "nangman"]


def test_the_model_is_asked_when_the_dictionary_cannot_be(monkeypatch) -> None:
    from app.services import flashcard_generation
    from app.services.flashcard_generation import meaning_beyond_spelling

    asked: list[str] = []

    async def no_dictionary(word, language):
        return None

    async def model(*, word, line, language):
        asked.append(word)
        return "crucible"

    monkeypatch.setattr(flashcard_generation, "lookup_word", no_dictionary)
    monkeypatch.setattr(flashcard_generation, "generate_word_meaning", model)
    monkeypatch.setattr(
        flashcard_generation, "get_settings", lambda: SimpleNamespace(ai_enabled_for=lambda feature: True)
    )
    flashcard_generation._rescued.clear()

    assert asyncio.run(meaning_beyond_spelling("Dogani", "도가니", "도가니 사리기", "ko")) == "crucible"
    assert asyncio.run(meaning_beyond_spelling("Dogani", "도가니", "도가니 사리기", "ko")) == "crucible"
    assert asked == ["도가니"]  # remembered
    assert asyncio.run(meaning_beyond_spelling("traffic light", "신호등", "신호등", "ko")) == "traffic light"


def test_a_refused_dictionary_request_is_not_remembered_as_no_such_word(monkeypatch) -> None:
    import httpx

    from app.services import dictionary

    refused = [True]

    async def fake_get(self, url, **_):
        request = httpx.Request("GET", url)
        if refused[0]:
            return httpx.Response(429, request=request)
        if url == dictionary.WIKTIONARY_API_URL:  # which of the word's readings there is a page for
            return httpx.Response(200, json={"query": {"pages": [{"title": "도가니"}]}}, request=request)
        return httpx.Response(200, json={"ko": [{"definitions": [{"definition": "crucible"}]}]}, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    dictionary._cache.pop(("ko", "도가니"), None)
    assert asyncio.run(dictionary.lookup_word("도가니", "ko")) is None
    refused[0] = False
    assert asyncio.run(dictionary.lookup_word("도가니", "ko")).meaning == "crucible"
    dictionary._cache.pop(("ko", "도가니"), None)


def test_the_note_does_not_repeat_its_own_label() -> None:
    from app.services.openai_client import clean_line_note

    assert clean_line_note("In this line, '도가니' means a state of chaos.") == "'도가니' means a state of chaos."
    assert clean_line_note("in this line:  slang for a mess.") == "Slang for a mess."
    assert clean_line_note("Slang for a mess.") == "Slang for a mess."


def test_scattered_small_words_are_not_what_the_line_says(monkeypatch) -> None:
    from app.services import flashcard_generation
    from app.services.flashcard_generation import word_in_line

    def marked(text, spans):
        async def fake_align(line, start, end, language):
            return SimpleNamespace(text=text, spans=spans)

        return fake_align

    monkeypatch.setattr(flashcard_generation, "align_selection", marked("A Melody from Long Ago", [(0, 1), (14, 18)]))
    assert asyncio.run(word_in_line("いつ", "いつかのメロディー", "ja")) is None

    monkeypatch.setattr(flashcard_generation, "align_selection", marked("A Melody from Long Ago", [(2, 8)]))
    assert asyncio.run(word_in_line("メロディー", "いつかのメロディー", "ja")) == "Melody"


def test_a_stray_word_from_the_line_gives_way_to_the_dictionary(monkeypatch) -> None:
    from app.services.dictionary import WordEntry
    from app.services.flashcard_generation import sense_for_line

    # Looked up by its own dictionary form, the entry wins over a mark gone astray.
    assert sense_for_line(("to do", "to make"), "to do", "still", trust_dictionary=True) == "to do"
    assert sense_for_line(("leash", "lead"), "leash", "Leave") == "Leave"

    entries = {
        "する": WordEntry(meaning="to do, to carry out; to make", glosses=("to do", "to carry out", "to make")),
        "猫": WordEntry(meaning="cat", glosses=("cat",)),
    }

    async def lookup(word, _language):
        return entries.get(word)

    monkeypatch.setattr(card_titles, "lookup_word", lookup)
    monkeypatch.setattr(card_titles, "LOOKUP_SPACING_SECONDS", 0)

    def made(front, meaning, translation, notes=None):
        return SimpleNamespace(
            front_word=front, meaning=meaning, example_translation=translation, notes=notes, language="ja"
        )

    stray = made("する", "still", "Even if you pretend to be smart, you can still get hurt.")
    by_form = made("して", "even", "Even if you pretend, you do it.", "Dictionary form: する")
    right = made("猫", "cat", "The cat sleeps.")
    typed = made("する", "to perform", "You can still get hurt.")
    unknown = made("ボーッと", "still", "Still spaced out.")
    session = FakeSession([stray, by_form, right, typed, unknown])

    assert asyncio.run(card_titles.repair_mismarked_meanings(session)) == 2
    assert stray.meaning == "to do, to carry out"
    assert by_form.meaning == "to do, to carry out"
    assert (right.meaning, typed.meaning, unknown.meaning) == ("cat", "to perform", "still")
    assert session.commits == 1


def test_long_usage_remarks_are_left_off_a_cards_meaning() -> None:
    from app.services.dictionary import first_sense

    assert first_sense("to be (followed by substantives only); correct") == "to be"
    assert first_sense("bank (of a river); shore") == "bank (of a river)"
    assert first_sense("(used to show that something is done for someone)") == (
        "(used to show that something is done for someone)"
    )


def test_gaps_to_fill_are_left_out_of_a_meaning() -> None:
    from app.services.dictionary import all_senses, first_sense

    assert first_sense("appearing ..., looking ...; like, similar to") == "appearing, looking"
    assert all_senses("appearing ..., looking ...; like, similar to") == "appearing, looking; like, similar to"
