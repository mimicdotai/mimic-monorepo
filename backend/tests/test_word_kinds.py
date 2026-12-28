"""Japanese words written the same are told apart by the kind of word sung: に the particle is
not 二, "two". Jisho lists the particle third; the sweep of common words found thirty of these."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.routers import lyrics as lyrics_router
from app.services import card_titles, flashcard_generation
from app.services.dictionary import entry_for_kind, parse_jisho
from app.services.lyric_tokens import japanese_word_kind

NI = {
    "data": [
        {
            "japanese": [{"word": "二", "reading": "に"}],
            "senses": [
                {"english_definitions": ["two", "2"], "parts_of_speech": ["Numeric"]},
                {"english_definitions": ["Two (number)"], "parts_of_speech": ["Wikipedia definition"]},
            ],
        },
        {
            "japanese": [{"word": "荷", "reading": "に"}],
            "senses": [{"english_definitions": ["load", "baggage"], "parts_of_speech": ["Noun"]}],
        },
        {
            "japanese": [{"reading": "に"}],
            "senses": [{"english_definitions": ["at", "in", "on"], "parts_of_speech": ["Particle"]}],
        },
        {
            "japanese": [{"word": "煮", "reading": "に"}],
            "senses": [{"english_definitions": ["simmered dish"], "parts_of_speech": ["Noun, used as a suffix"]}],
        },
        {
            "japanese": [{"word": "二階", "reading": "にかい"}],
            "senses": [{"english_definitions": ["second floor"], "parts_of_speech": ["Noun"]}],
        },
    ]
}


def test_an_entry_knows_what_kinds_of_word_it_can_be() -> None:
    entry = parse_jisho(NI, "に")
    assert (entry.dictionary_form, entry.kinds) == ("二", ("noun",))
    assert [(other.dictionary_form, other.kinds) for other in entry.alternatives] == [
        ("荷", ("noun",)),
        ("に", ("particle",)),
        ("煮", ("noun",)),
    ]
    # Written in kana in the dictionary itself, or marked as usually written so.
    assert [other.kana_word for other in entry.alternatives] == [False, True, False]
    marked = {"data": [{"japanese": [{"word": "事", "reading": "こと"}], "senses": [
        {"english_definitions": ["thing"], "parts_of_speech": ["Noun"], "tags": ["Usually written using kana alone"]}]}]}
    assert parse_jisho(marked, "こと").kana_word


def test_an_encyclopedias_line_is_not_a_meaning() -> None:
    entry = parse_jisho(NI, "に")
    assert entry.meaning == "two, 2"
    assert "Two (number)" not in entry.glosses
    # Where it is all the dictionary has, it is still better than nothing.
    only = {"data": [{"japanese": [{"word": "渋谷", "reading": "しぶや"}], "senses": [
        {"english_definitions": ["Shibuya"], "parts_of_speech": ["Wikipedia definition"]}]}]}
    assert parse_jisho(only, "渋谷").meaning == "Shibuya"


def test_the_kind_of_word_sung_chooses_between_words_written_the_same() -> None:
    entry = parse_jisho(NI, "に")
    particle = entry_for_kind(entry, "particle")
    assert (particle.dictionary_form, particle.meaning) == ("に", "at, in, on")
    assert particle.alternatives == ()
    # A word that can be this kind stays first, and only words of its kind are left beside it.
    noun = entry_for_kind(entry, "noun")
    assert noun.dictionary_form == "二"
    assert [other.dictionary_form for other in noun.alternatives] == ["荷", "煮"]
    # Nothing to go by, or a kind none of them can be: the dictionary's own order stands.
    assert entry_for_kind(entry, None) is entry
    assert entry_for_kind(entry, "verb") is entry
    assert entry_for_kind(None, "particle") is None


def test_an_exclamation_has_no_part_of_speech_in_the_dictionary() -> None:
    hey = {"data": [{"japanese": [{"reading": "おい"}], "senses": [{"english_definitions": ["hey!", "say!"], "parts_of_speech": []}]}]}
    assert parse_jisho(hey, "おい").kinds == ("interjection",)


def test_the_kind_of_a_word_is_read_from_its_line() -> None:
    assert japanese_word_kind("に", "君に会いたい") == "particle"
    assert japanese_word_kind("二", "二に三を足す") == "noun"
    assert japanese_word_kind("そば", "そばにいてね") == "noun"
    # Without a line, or when the word is not one of the line's words, it is read standing alone.
    assert japanese_word_kind("に") == "particle"
    assert japanese_word_kind("に", "海で泳いだ") == "particle"
    assert japanese_word_kind("") is None
    assert japanese_word_kind("君に会いたい") is None  # several words: no one kind


def no_marks(monkeypatch: pytest.MonkeyPatch, module) -> None:
    """No translator is set up in the tests: nothing marks the word's place in the line."""

    async def no_word(word: str, language: str | None, *, context: str | None = None) -> None:
        return None

    monkeypatch.setattr(module, "translate_word", no_word)


def test_a_card_for_a_particle_says_the_particle(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_lookup(word: str, language: str):
        return parse_jisho(NI, "に") if word == "に" else None

    async def fake_translate(text: str, language: str | None) -> str | None:
        return "I want to see you"

    monkeypatch.setattr(flashcard_generation, "lookup_word", fake_lookup)
    monkeypatch.setattr(flashcard_generation, "translate_text", fake_translate)
    no_marks(monkeypatch, flashcard_generation)
    content = asyncio.run(
        flashcard_generation._dictionary_flashcard_content(
            selection_type="word", selected_text="に", context_line="君に会いたい", language="ja"
        )
    )
    assert content["meaning"] == "at, in, on"
    assert content["notes"] is None  # に is its own dictionary form: not "Dictionary form: 二"


def test_the_lyrics_screen_says_the_particle_too(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_lookup(word: str, language: str):
        return parse_jisho(NI, "に") if word == "に" else None

    async def same(meaning: str, word: str, line: str, language: str) -> str:
        return meaning

    monkeypatch.setattr(lyrics_router, "lookup_word", fake_lookup)
    monkeypatch.setattr(lyrics_router, "meaning_beyond_spelling", same)
    no_marks(monkeypatch, lyrics_router)

    def tapped(word: str, line: str):
        body = lyrics_router.WordMatchRequest(word=word, language="ja", line=line, translation="I want to see you")
        return asyncio.run(lyrics_router.match_word_in_translation(body, SimpleNamespace()))

    answer = tapped("に", "君に会いたい")
    assert answer.meaning == "at, in, on"
    assert answer.dictionary_form == "に"


def test_saved_cards_that_took_the_wrong_word_are_repaired(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_lookup(word: str, language: str):
        return parse_jisho(NI, "に") if word == "に" else None

    monkeypatch.setattr(card_titles, "lookup_word", fake_lookup)
    monkeypatch.setattr(card_titles, "LOOKUP_SPACING_SECONDS", 0)

    def saved(meaning: str, notes: str | None, lyric: str = "君に会いたい"):
        return SimpleNamespace(
            front_word="に", meaning=meaning, notes=notes, example_lyric=lyric, example_translation="I want to see you",
            selection_type="word", language="ja", created_at=datetime(2026, 12, 1, tzinfo=UTC),
        )

    wrong = saved("two", "Dictionary form: 二\nFrom the line: 君に会いたい")
    only_note = saved("two, 2", "Dictionary form: 二")
    typed = saved("to (someone)", None)  # the learner's own words are never replaced
    number = saved("two", "Dictionary form: 二", lyric="二に三を足す")  # here に is still the particle
    cards = [wrong, only_note, typed, number]

    class Session:
        commits = 0

        async def execute(self, _statement):
            return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: cards))

        async def commit(self):
            self.commits += 1

    session = Session()
    assert asyncio.run(card_titles.repair_homograph_meanings(session)) == 3
    assert session.commits == 1
    assert (wrong.meaning, wrong.notes) == ("at, in, on", "From the line: 君に会いたい")
    assert (only_note.meaning, only_note.notes) == ("at, in, on", None)
    assert (typed.meaning, typed.notes) == ("to (someone)", None)
    assert number.meaning == "at, in, on"
    # A second run finds nothing left to do.
    assert asyncio.run(card_titles.repair_homograph_meanings(session)) == 0


def test_a_saved_card_gets_the_meaning_checked_by_hand(monkeypatch: pytest.MonkeyPatch) -> None:
    # かも was answered with 鴨, "duck". Its meaning is now checked by hand, and the dictionary's
    # entry stands beside it: a card that says "duck" is one the dictionary's first entry made.
    from app.services.dictionary import with_fixed_meaning

    duck = {
        "data": [
            {
                "japanese": [{"word": "鴨", "reading": "かも"}],
                "senses": [{"english_definitions": ["duck"], "parts_of_speech": ["Noun"]}],
            },
            {
                "japanese": [{"reading": "かも"}],
                "senses": [{"english_definitions": ["may", "might"], "parts_of_speech": ["Particle"]}],
            },
        ]
    }

    async def fake_lookup(word: str, language: str):
        return with_fixed_meaning(parse_jisho(duck, word), word, language) if word == "かも" else None

    monkeypatch.setattr(card_titles, "lookup_word", fake_lookup)
    monkeypatch.setattr(card_titles, "LOOKUP_SPACING_SECONDS", 0)

    def saved(meaning: str, notes: str | None, translation: str):
        return SimpleNamespace(
            front_word="かも", meaning=meaning, notes=notes, example_lyric="会えるかも", example_translation=translation,
            selection_type="word", language="ja", created_at=datetime(2026, 12, 1, tzinfo=UTC),
        )

    wrong = saved("duck", "Dictionary form: 鴨", "Maybe we can meet")
    typed = saved("perhaps", None, "Maybe we can meet")  # the learner's own words stay
    bird = saved("duck", "Dictionary form: 鴨", "A duck on the pond")  # here it is the bird

    class Session:
        commits = 0

        async def execute(self, _statement):
            return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: [wrong, typed, bird]))

        async def commit(self):
            self.commits += 1

    session = Session()
    assert asyncio.run(card_titles.repair_homograph_meanings(session)) == 1
    assert (wrong.meaning, wrong.notes) == ("maybe, might (short for かもしれない)", None)
    assert typed.meaning == "perhaps"
    assert (bird.meaning, bird.notes) == ("duck", "Dictionary form: 鴨")
    assert asyncio.run(card_titles.repair_homograph_meanings(session)) == 0


VERY = {
    "data": [
        {
            "japanese": [{"word": "迚も", "reading": "とても"}],
            "senses": [
                {
                    "english_definitions": ["very", "awfully", "exceedingly"],
                    "parts_of_speech": ["Adverb (fukushi)"],
                    "tags": ["Usually written using kana alone"],
                }
            ],
        }
    ]
}
DO = {
    "data": [
        {
            "japanese": [{"word": "遣る", "reading": "やる"}],
            "senses": [
                {
                    "english_definitions": ["to do", "to undertake"],
                    "parts_of_speech": ["Godan verb with 'ru' ending"],
                    "tags": ["Usually written using kana alone"],
                }
            ],
        }
    ]
}


def test_a_word_written_in_kana_is_not_given_a_kanji_nobody_writes(monkeypatch: pytest.MonkeyPatch) -> None:
    # Jisho files とても under 迚も and やる under 遣る. A card said "Dictionary form: 迚も".
    async def fake_lookup(word: str, language: str):
        return {"とても": parse_jisho(VERY, "とても"), "やる": parse_jisho(DO, "やる")}.get(word)

    async def fake_translate(text: str, language: str | None) -> str | None:
        return "I will do it, very much so"

    monkeypatch.setattr(flashcard_generation, "lookup_word", fake_lookup)
    monkeypatch.setattr(flashcard_generation, "translate_text", fake_translate)
    no_marks(monkeypatch, flashcard_generation)

    def card(word: str, line: str) -> dict:
        return asyncio.run(
            flashcard_generation._dictionary_flashcard_content(
                selection_type="word", selected_text=word, context_line=line, language="ja"
            )
        )

    assert card("とても", "とても好き")["notes"] is None
    # A sung form still names its dictionary form, as it is written.
    assert card("やって", "やってみる")["notes"] == "Dictionary form: やる"

    # The lyrics screen says the same.
    async def same(meaning: str, word: str, line: str, language: str) -> str:
        return meaning

    monkeypatch.setattr(lyrics_router, "lookup_word", fake_lookup)
    monkeypatch.setattr(lyrics_router, "meaning_beyond_spelling", same)
    no_marks(monkeypatch, lyrics_router)
    body = lyrics_router.WordMatchRequest(word="とても", language="ja", line="とても好き", translation="I like it very much")
    assert asyncio.run(lyrics_router.match_word_in_translation(body, SimpleNamespace())).dictionary_form == "とても"


def test_a_word_in_latin_letters_is_not_answered_with_a_japanese_word_that_means_it() -> None:
    # Jisho searches "a" as English and answers 亜, "sub-, second-rate": that is not the word.
    answer = {
        "data": [
            {
                "japanese": [{"word": "亜", "reading": "あ"}],
                "senses": [{"english_definitions": ["sub-", "second-rate"], "parts_of_speech": ["Prefix"]}],
            },
            {
                "japanese": [{"word": "ＯＫ", "reading": "オーケー"}],
                "senses": [{"english_definitions": ["OK", "okay"], "parts_of_speech": ["Noun"]}],
            },
        ]
    }
    assert parse_jisho(answer, "a") is None
    assert parse_jisho(answer, "the") is None
    # A word the dictionary writes in those letters is still found, whatever their width or case.
    assert parse_jisho(answer, "ok").first_sense == "OK, okay"
    # A Japanese word keeps the dictionary's first answer.
    assert parse_jisho(answer, "あ").first_sense == "sub-, second-rate"


def test_a_dictionary_that_does_not_answer_is_not_taken_for_no_such_word() -> None:
    import httpx
    import pytest

    from app.services import dictionary

    class Down:
        async def get(self, url, **_):
            return httpx.Response(502, request=httpx.Request("GET", url))

    with pytest.raises(httpx.HTTPStatusError):
        # A form the server's own dictionary does not list, so Jisho is asked.
        asyncio.run(dictionary.lookup_entry(Down(), "食べました", "ja"))
