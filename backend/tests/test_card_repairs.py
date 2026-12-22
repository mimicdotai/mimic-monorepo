"""Older cards that still show what the dictionary's page used to put first are given the
meaning the look-up gives today. A card that does not show that first line is never touched."""

import asyncio
import uuid
from urllib.parse import unquote

import httpx
import pytest

from app.services import card_repairs, dictionary
from app.services.card_repairs import (
    Outcome,
    SavedCard,
    decide,
    examine,
    first_answers,
    first_definition_then,
    first_sense_then,
    own_first,
    spellings_then,
    sung_forms,
    with_dictionary_form,
)
from app.services.dictionary import CHECKED_BY_HAND, WordEntry

PAGE = "https://en.wiktionary.org/api/rest_v1/page/definition/"


def link(word: str) -> str:
    return f'<a rel="mw:WikiLink" href="/wiki/{word}" title="{word}">{word}</a>'


def form_of(text: str, word: str, language: str) -> str:
    """A form that only points at its word, the way the dictionary marks it."""
    return (
        f'<span class="form-of-definition use-with-mention" about="#mwt1">{text} '
        f'<span class="form-of-definition-link"><i class="Latn mention" lang="{language}">'
        f'<a rel="mw:WikiLink" href="/wiki/{word}#X" title="{word}">{word}</a></i></span></span>'
    )


def page(key: str, language: str, *parts: tuple[str, list[str]]) -> dict:
    return {
        key: [
            {"partOfSpeech": part, "language": language, "definitions": [{"definition": text} for text in definitions]}
            for part, definitions in parts
        ]
    }


LETTER_D = f'<span class="use-with-mention">The name of the {link("Latin script")} letter <i>{link("D")}</i>.</span>'
DE = page("fr", "French", ("Letter", [LETTER_D]), ("Preposition", [link("of"), link("from")]))
CHATS = page("fr", "French", ("Noun", [form_of("plural of", "chat", "fr")]))
CHAT = page("fr", "French", ("Noun", [link("cat")]))
SON = page("es", "Spanish", ("Noun", [f"{link('tone')} (pleasant sound)", "an Afro-Cuban kind of music"]))
NI = {
    "data": [
        {
            "japanese": [{"word": "二", "reading": "に"}],
            "senses": [{"english_definitions": ["two", "2"], "parts_of_speech": ["Numeric"]}],
        },
        {
            "japanese": [{"reading": "に"}],
            "senses": [{"english_definitions": ["at", "in", "on"], "parts_of_speech": ["Particle"]}],
        },
    ]
}


class Dictionary:
    """Stands in for the dictionaries: answers by page title or by the word searched for, and
    remembers what was asked."""

    def __init__(self, pages: dict[str, dict | int], searches: dict[str, dict] | None = None) -> None:
        self.pages = pages
        self.searches = searches or {}
        self.asked: list[str] = []

    async def get(self, url: str, *, params: dict | None = None, headers: dict | None = None) -> httpx.Response:
        request = httpx.Request("GET", url)
        if params and "titles" in params:
            # Which of these words there is a page for (asked of a Korean word).
            there = [
                {"title": title} if isinstance(self.pages.get(title), dict) else {"title": title, "missing": True}
                for title in params["titles"].split("|")
            ]
            return httpx.Response(200, json={"query": {"pages": there}}, request=request)
        if params:
            self.asked.append(params["keyword"])
            return httpx.Response(200, json=self.searches.get(params["keyword"], {"data": []}), request=request)
        title = unquote(url.removeprefix(PAGE))
        self.asked.append(title)
        answer = self.pages.get(title, 404)
        if isinstance(answer, int):
            return httpx.Response(answer, request=request)
        return httpx.Response(200, json=answer, request=request)


def saved(word: str, meaning: str, language: str, *, notes: str | None = None, line: str = "", translation: str = ""):
    return SavedCard(uuid.uuid4(), language, word, meaning, notes, line, translation)


def looked_at(source: Dictionary, card: SavedCard) -> Outcome:
    return asyncio.run(examine(card_repairs._Pages(source, 0), card))


@pytest.fixture
def no_checked_meanings(monkeypatch: pytest.MonkeyPatch) -> None:
    """The dictionary alone: a word that is given a checked meaning later does not change
    what these tests say."""
    monkeypatch.setattr(dictionary, "fixed_meaning", lambda word, language: None)


# --- What the old reading put first ------------------------------------------------------------


def test_the_old_reading_put_the_pages_first_line_first() -> None:
    # Whatever it was: the name of a letter, or a form that only points at its word.
    assert first_definition_then(DE, "fr") == "The name of the Latin script letter D."
    assert first_definition_then(CHATS, "fr") == "plural of chat"
    assert first_definition_then(SON, "es") == "tone (pleasant sound)"
    # A definition with nothing in it is passed over, and "&amp;" is read as "&".
    untidy = page("fr", "French", ("Noun", ["<span></span>", "  salt &amp;   pepper "]))
    assert first_definition_then(untidy, "fr") == "salt & pepper"
    # Only the language's own part of the page was read.
    assert first_definition_then(DE, "es") is None
    # Norwegian is filed under "other", where the old reading never looked.
    assert first_definition_then(page("other", "Norwegian Bokmål", ("Noun", ["house"])), "no") is None
    assert first_definition_then(None, "fr") is None
    assert first_definition_then({"fr": "not a list of entries"}, "fr") is None


def test_the_pages_the_old_reading_asked_for() -> None:
    assert spellings_then("de", "fr") == ["de"]
    assert spellings_then("Paris", "fr") == ["Paris", "paris"]
    # A German noun was also tried with its capital, and a Korean word without its particle.
    assert spellings_then("haus", "de") == ["haus", "Haus"]
    assert spellings_then("Haus", "de") == ["Haus", "haus"]
    assert spellings_then("사랑을", "ko") == ["사랑을", "사랑"]
    assert spellings_then("우리", "ko") == ["우리"]


def test_a_meaning_is_cut_as_it_was_cut_then() -> None:
    assert first_sense_then("to do, to carry out; to make into") == "to do, to carry out"
    assert first_sense_then("to be (followed by a noun only); to exist") == "to be"
    assert first_sense_then("buckwheat (Fagopyrum esculentum)") == "buckwheat"
    assert first_sense_then("tone (pleasant sound)") == "tone (pleasant sound)"  # a short bracket stayed
    assert first_sense_then("and so on...") == "and so on"


def test_what_counts_as_the_first_line() -> None:
    answers = first_answers("To do, to carry out (something that takes a long time); to make into.")
    assert "to do, to carry out" in answers  # as it was cut
    assert "to do, to carry out (something that takes a long time)" in answers  # before brackets were cut
    assert "to do, to carry out (something that takes a long time); to make into" in answers  # whole
    assert "to make into" not in answers  # a later sense was the line's choice, not the first line
    assert first_answers(None) == set() and first_answers("") == set()


def test_a_checked_meaning_stands_before_the_dictionarys_own_first_entry() -> None:
    own = WordEntry(meaning="duck", source="Jisho")
    checked = WordEntry(meaning="maybe, might", source=CHECKED_BY_HAND, alternatives=(own,))
    assert own_first(own) is own
    assert own_first(checked) is own
    assert own_first(WordEntry(meaning="maybe", source=CHECKED_BY_HAND)) is None  # the dictionary had nothing
    assert own_first(None) is None


def test_a_card_titled_with_its_dictionary_form_is_also_looked_up_as_sung() -> None:
    card = saved("낭만", "romance", "ko", line="그래, 낭만을 찾아서 낭만이!")
    assert sung_forms(card, "낭만") == ["낭만을", "낭만이"]
    assert sung_forms(saved("낭만", "romance", "ko", line="낭만"), "낭만") == []
    # Only where cards are titled with a dictionary form at all.
    assert sung_forms(saved("chat", "cat", "fr", line="les chats"), "chat") == []


# --- The card's notes ----------------------------------------------------------------------


def test_the_dictionary_form_is_noted_as_on_a_card_made_today() -> None:
    assert with_dictionary_form(None, "chat", "chats", "fr") == "Dictionary form: chat"
    assert with_dictionary_form("In this line: cats", "chat", "chats", "fr") == "Dictionary form: chat\nIn this line: cats"
    # A form already named is replaced where it stands, and the other lines stay.
    notes = "From the song\nDictionary form: chatte\nIn this line: cats"
    assert with_dictionary_form(notes, "chat", "chats", "fr") == "From the song\nDictionary form: chat\nIn this line: cats"
    # A word that is its own dictionary form has none to name.
    assert with_dictionary_form(None, "de", "de", "fr") is None
    assert with_dictionary_form("In this line: of", None, "de", "fr") == "In this line: of"
    # Outside Japanese a form already noted is left when there is none to put in its place.
    assert with_dictionary_form("Dictionary form: être", None, "est", "fr") == "Dictionary form: être"


def test_a_japanese_word_that_is_its_own_dictionary_form_loses_the_note() -> None:
    notes = "Dictionary form: 二\nIn this line: to you"
    assert with_dictionary_form(notes, "に", "に", "ja") == "In this line: to you"
    assert with_dictionary_form("Dictionary form: 二", None, "に", "ja") is None
    # The form the word has in its line is not the mistake: it stays.
    assert with_dictionary_form("Dictionary form: 笑う", None, "笑ってた", "ja", keep="笑う") == "Dictionary form: 笑う"
    assert with_dictionary_form("Dictionary form: 二", None, "に", "ja", keep="笑う") is None


# --- Whether a card is changed -------------------------------------------------------------

THEN = {"tone (pleasant sound)"}


def test_a_card_showing_the_old_first_line_gets_todays_meaning() -> None:
    card = saved("son", "Tone (pleasant sound).", "es", translation="They are my friends")
    outcome = decide(card, THEN, ("to be", "ser"))
    assert (outcome.changed, outcome.new_meaning, outcome.form) == (True, "to be", "ser")


def test_a_meaning_that_is_not_the_old_first_line_is_left_alone() -> None:
    typed = saved("son", "they are (my own note)", "es", translation="They are my friends")
    assert not decide(typed, THEN, ("to be", "ser")).changed
    assert not decide(saved("son", "", "es"), THEN, ("to be", "ser")).changed
    # Nothing found today, or the same thing: nothing to change.
    card = saved("son", "tone (pleasant sound)", "es")
    assert not decide(card, THEN, None).changed
    assert not decide(card, THEN, ("Tone (pleasant sound)", None)).changed
    assert not decide(card, THEN, ("", None)).changed


def test_a_card_is_never_given_something_worse() -> None:
    card = saved("son", "tone (pleasant sound)", "es")
    assert not decide(card, THEN, ("third-person plural present indicative of ser", "ser")).changed
    assert not decide(card, THEN, ("The name of the Latin-script letter S.", None)).changed


def test_a_first_line_the_cards_own_line_uses_is_kept() -> None:
    sung = saved("son", "tone (pleasant sound)", "es", translation="The tone of your voice")
    assert not decide(sung, THEN, ("to be", "ser")).changed
    # What stands in brackets is a remark, not the meaning: "sound" alone does not keep it.
    remark = saved("son", "tone (pleasant sound)", "es", translation="They are the sound of the city")
    assert decide(remark, THEN, ("to be", "ser")).changed
    # A meaning of small words is looked for word for word: "por" was "by" in this line.
    by = saved("por", "by", "es", translation="She walked by the sea")
    assert not decide(by, {"by"}, ("for, because of", None)).changed
    assert decide(saved("por", "by", "es", translation="I did it for you"), {"by"}, ("for, because of", None)).changed
    # Where the line uses today's meaning as well, the card says what a card made today says.
    both = saved("son", "tone (pleasant sound)", "es", translation="The tone and the sound of the rain")
    assert decide(both, THEN, ("sound", None)).new_meaning == "sound"


def test_a_first_line_that_is_no_meaning_goes_even_where_the_line_has_its_words() -> None:
    card = saved("chats", "plural of chat", "fr", translation="We chat about the plural of words")
    assert decide(card, {"plural of chat"}, ("cat", "chat")).new_meaning == "cat"


# --- Looking at a card ---------------------------------------------------------------------


def test_the_name_of_a_letter_gives_way_to_the_word(no_checked_meanings) -> None:
    source = Dictionary({"de": DE})
    outcome = looked_at(source, saved("de", "The name of the Latin script letter D.", "fr", translation="The end of the day"))
    assert (outcome.new_meaning, outcome.form) == ("of", None)
    assert source.asked == ["de"]  # the page is fetched once, for then and for now


def test_a_form_that_only_pointed_at_its_word_gets_the_words_meaning(no_checked_meanings) -> None:
    source = Dictionary({"chats": CHATS, "chat": CHAT})
    outcome = looked_at(source, saved("chats", "plural of chat", "fr", translation="The cats are asleep"))
    assert (outcome.new_meaning, outcome.form) == ("cat", "chat")


def test_a_meaning_the_learner_typed_is_not_even_looked_up_again(no_checked_meanings) -> None:
    source = Dictionary({"de": DE})
    outcome = looked_at(source, saved("de", "of, from (my teacher's note)", "fr"))
    assert not outcome.changed
    assert source.asked == ["de"]
    # Nor is a sense further down the page: the card's line chose it when the card was made.
    assert not looked_at(Dictionary({"de": DE}), saved("de", "from", "fr", translation="I come from here")).changed
    # A card without a word or without a meaning has nothing to compare.
    assert not looked_at(source, saved(" ", "of", "fr")).changed
    assert not looked_at(source, saved("de", " ", "fr")).changed


def test_a_word_with_a_checked_meaning_gets_it(monkeypatch: pytest.MonkeyPatch) -> None:
    checked = {("son", "es"): ("to be", "ser")}
    monkeypatch.setattr(dictionary, "fixed_meaning", lambda word, language: checked.get((word, language)))
    source = Dictionary({"son": SON})
    card = saved("son", "tone (pleasant sound)", "es", notes="In this line: they are", translation="They are my friends")
    outcome = looked_at(source, card)
    assert (outcome.new_meaning, outcome.form) == ("to be", "ser")
    # In a line about a sound, the dictionary's own word is still the one that was sung.
    sound = saved("son", "tone (pleasant sound)", "es", translation="The tone of your voice")
    assert not looked_at(Dictionary({"son": SON}), sound).changed


def test_a_card_renamed_to_its_dictionary_form_is_found_by_the_word_as_sung(no_checked_meanings) -> None:
    # 나는 has a page of its own, and its first line is what the card was given. The card has
    # since been renamed 나.
    pages = {
        "나는": page("ko", "Korean", ("Pronoun", ["topic-marked form of 나"])),
        "나": page("ko", "Korean", ("Pronoun", [link("I"), link("me")])),
    }
    card = saved("나", "topic-marked form of 나", "ko", line="나는 간다", translation="I am going")
    assert looked_at(Dictionary(pages), card).new_meaning == "I"
    # Titled as sung, the same card is found the plain way.
    as_sung = saved("나는", "topic-marked form of 나", "ko", line="나는 간다", translation="I am going")
    assert looked_at(Dictionary(pages), as_sung).changed


def test_a_chinese_word_is_no_longer_the_name_written_the_same(no_checked_meanings) -> None:
    source = Dictionary({})
    outcome = looked_at(source, saved("法", "France", "zh", translation="Nobody is above it"))
    assert outcome.new_meaning == "law"
    # Of the word's senses, the one the card's line uses.
    assert looked_at(source, saved("法", "France", "zh", translation="There is no other way")).new_meaning == "way"
    assert source.asked == []  # the Chinese dictionary is kept on the server: nothing is asked
    # The sense a line chose, and a word the dictionary does not have, are left alone.
    assert not looked_at(source, saved("法", "method", "zh")).changed
    assert not looked_at(source, saved("法法法法法", "France", "zh")).changed


def test_a_japanese_particle_is_no_longer_the_number_written_the_same(no_checked_meanings) -> None:
    source = Dictionary({}, {"に": NI})
    card = saved(
        "に", "two, 2", "ja", notes="Dictionary form: 二\nIn this line: to you",
        line="君に会いたい", translation="I want to see you",
    )
    outcome = looked_at(source, card)
    assert (outcome.new_meaning, outcome.form) == ("at, in, on", "に")
    assert with_dictionary_form(card.notes, outcome.form, "に", "ja", outcome.keep_form) == "In this line: to you"
    assert source.asked == ["に"]
    # A meaning that did not come from the dictionary's first entry stays.
    typed = saved("に", "to (someone)", "ja", line="君に会いたい", translation="I want to see you")
    assert not looked_at(Dictionary({}, {"に": NI}), typed).changed


def test_a_dictionary_that_does_not_answer_is_not_taken_for_an_answer(no_checked_meanings) -> None:
    card = saved("de", "The name of the Latin script letter D.", "fr")
    with pytest.raises(httpx.HTTPStatusError):
        looked_at(Dictionary({"de": 429}), card)
    with pytest.raises(httpx.HTTPStatusError):
        looked_at(Dictionary({"de": 503}), card)


def test_a_page_is_fetched_once_and_requests_are_spaced(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []

    async def no_sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(card_repairs.asyncio, "sleep", no_sleep)
    source = Dictionary({"de": DE, "busy": 429})
    pages = card_repairs._Pages(source, 5.0)

    async def ask() -> None:
        for title in ("de", "de", "nothing", "nothing", "busy", "busy"):
            await pages.get(PAGE + title)

    asyncio.run(ask())
    # What a page says, and that there is none, are kept. "Too many requests" is asked again.
    assert source.asked == ["de", "nothing", "busy", "busy"]
    assert pages.requests == 4
    assert len(waits) == 3 and all(0 < wait <= 5.0 for wait in waits)


# --- A whole run -----------------------------------------------------------------------------


class Session:
    commits = 0

    async def commit(self) -> None:
        self.commits += 1


def run(monkeypatch: pytest.MonkeyPatch, cards: list[SavedCard], answers: dict[str, object]) -> tuple[int, list[Outcome], list[float]]:
    written: list[Outcome] = []
    pauses: list[float] = []

    async def unexamined(session, limit=0):
        return cards

    async def fake_examine(pages, card):
        answer = answers[card.word]
        if isinstance(answer, Exception):
            raise answer
        return answer(card)

    async def save(session, outcome):
        written.append(outcome)
        return outcome.changed

    async def pause(seconds: float) -> None:
        pauses.append(seconds)

    monkeypatch.setattr(card_repairs, "unexamined_cards", unexamined)
    monkeypatch.setattr(card_repairs, "examine", fake_examine)
    monkeypatch.setattr(card_repairs, "save_outcome", save)
    monkeypatch.setattr(card_repairs.asyncio, "sleep", pause)
    changed = asyncio.run(card_repairs.repair_dictionary_answers(Session(), pause=7.0))
    return changed, written, pauses


def refused(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("GET", PAGE + "x")
    return httpx.HTTPStatusError("refused", request=request, response=httpx.Response(status, request=request))


def test_every_card_looked_at_is_written_down_changed_or_not(monkeypatch: pytest.MonkeyPatch) -> None:
    cards = [saved("son", "tone", "es"), saved("de", "of", "fr"), saved("son", "tone", "es")]
    answers = {"son": lambda card: Outcome(card, "to be", "ser"), "de": lambda card: Outcome(card)}
    changed, written, pauses = run(monkeypatch, cards, answers)
    assert changed == 2
    assert sorted(outcome.card.word for outcome in written) == ["de", "son", "son"]
    assert pauses == []
    # The two cards of one word are looked at one after the other.
    words = [outcome.card.word for outcome in written]
    assert words in (["son", "son", "de"], ["de", "son", "son"])


def test_a_card_the_dictionary_did_not_answer_for_waits_for_the_next_start(monkeypatch: pytest.MonkeyPatch) -> None:
    cards = [saved("busy", "x", "fr"), saved("down", "x", "fr"), saved("de", "of", "fr")]
    answers = {
        "busy": refused(429),
        "down": httpx.ConnectError("no connection"),
        "de": lambda card: Outcome(card),
    }
    changed, written, pauses = run(monkeypatch, cards, answers)
    assert changed == 0
    assert [outcome.card.word for outcome in written] == ["de"]  # the other two are not written down
    assert pauses == [7.0, 7.0]


def test_a_word_that_cannot_be_asked_for_is_done_with(monkeypatch: pytest.MonkeyPatch) -> None:
    cards = [saved("a/b", "x", "fr")]
    changed, written, pauses = run(monkeypatch, cards, {"a/b": refused(400)})
    assert (changed, pauses) == (0, [])
    assert [(outcome.card.word, outcome.changed) for outcome in written] == [("a/b", False)]


def test_a_dictionary_that_stays_silent_ends_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    cards = [saved(f"word{number}", "x", "fr") for number in range(12)]
    answers = {card.word: refused(503) for card in cards}
    changed, written, pauses = run(monkeypatch, cards, answers)
    assert (changed, written) == (0, [])
    assert len(pauses) == card_repairs.MAX_UNANSWERED_IN_A_ROW - 1  # no wait after the last try


def test_with_nothing_to_look_at_the_dictionary_is_not_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    changed, written, pauses = run(monkeypatch, [], {})
    assert (changed, written, pauses) == (0, [], [])


def test_the_changes_are_listed_as_text() -> None:
    repaired = [
        card_repairs.RepairedMeaning("es", "son", "tone (pleasant sound)", "to be", 3),
        card_repairs.RepairedMeaning("zh", "法", "France", "law", 1),
    ]
    assert card_repairs.repaired_as_text(repaired).splitlines() == [
        "Card repair: 4 cards given a new meaning (2 different changes)",
        '[es] son: "tone (pleasant sound)" -> "to be" (3 cards)',
        '[zh] 法: "France" -> "law" (1 card)',
    ]
