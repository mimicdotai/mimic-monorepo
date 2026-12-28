"""Wiktionary from the server's own copy: a line of a Wiktextract file is kept small, handed
on as Wiktionary's own service would answer, and read by the code that reads those answers."""

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.services import dictionary, wiktextract, wiktionary_store
from app.services.wiktionary_import import files_of, source_url


def _entry(word, pos, *senses):
    return {"word": word, "pos": pos, "lang_code": "es", "senses": list(senses)}


def _sections(*entries):
    return [wiktextract.compact(entry) for entry in entries]


def _read(*entries, part=None):
    return dictionary.parse_wiktionary(
        wiktextract.page(_sections(*entries), "es", "Spanish"), "es", part
    )


def test_only_what_a_card_needs_is_kept():
    kept = wiktextract.compact(
        {
            "word": "casa",
            "pos": "noun",
            "lang_code": "es",
            "etymology_text": "From Latin casa.",
            "sounds": [{"ipa": "/ˈkasa/"}],
            "senses": [
                {
                    "glosses": ["house"],
                    "tags": ["feminine"],
                    "categories": ["x"],
                    "id": "1",
                }
            ],
        }
    )
    assert kept == {"p": "noun", "s": [{"g": ["house"]}]}
    assert (
        wiktextract.compact(
            {"word": "x", "pos": "noun", "senses": [{"tags": ["no-gloss"]}]}
        )
        is None
    )


def test_a_word_with_a_meaning_of_its_own():
    entry = _read(_entry("cuando", "conj", {"glosses": ["when"]}))
    assert entry.meaning == "when"
    assert entry.source == "Wiktionary"
    assert entry.points_to == ()


def test_a_form_names_the_word_it_is_a_form_of():
    entry = _read(
        _entry(
            "hablamos",
            "verb",
            {
                "glosses": [
                    "first-person plural present/preterite indicative of hablar"
                ],
                "form_of": [{"word": "hablar"}],
            },
        )
    )
    assert entry.only_points
    assert entry.points_to == ("hablar",)
    assert entry.points_part == ("Verb",)


def test_forms_listed_under_one_heading_point_to_the_word_once():
    entry = _read(
        _entry("casa", "noun", {"glosses": ["house"]}),
        _entry(
            "casa",
            "verb",
            {
                "glosses": [
                    "inflection of casar:",
                    "third-person singular present indicative",
                ],
                "form_of": [{"word": "casar"}],
            },
            {
                "glosses": [
                    "inflection of casar:",
                    "second-person singular imperative",
                ],
                "form_of": [{"word": "casar"}],
            },
        ),
    )
    assert entry.meaning == "house"
    assert entry.points_to == ("casar",)


def test_a_page_is_read_for_one_part_of_speech():
    noun = _entry("casa", "noun", {"glosses": ["house"]})
    verb = _entry(
        "casa",
        "verb",
        {
            "glosses": ["third-person singular present indicative of casar"],
            "form_of": [{"word": "casar"}],
        },
    )
    assert _read(noun, verb, part="Verb").points_to == ("casar",)
    assert _read(noun, verb, part="Noun").meaning == "house"


def test_text_from_the_file_cannot_become_markup():
    entry = _read(_entry("x", "noun", {"glosses": ['a <b>bold</b> & "quoted" thing']}))
    assert (
        "<b>"
        not in wiktextract.page(
            _sections(_entry("x", "noun", {"glosses": ["<b>x</b>"]})), "es", "Spanish"
        )["es"][0]["definitions"][0]["definition"]
    )
    assert "bold" in entry.meaning


def test_norwegian_is_three_files():
    assert [code for code, _ in files_of("no")] == ["nb", "no", "nn"]
    assert source_url("Norwegian Bokmål").endswith(
        "/Norwegian%20Bokm%C3%A5l/kaikki.org-dictionary-NorwegianBokm%C3%A5l.jsonl.gz"
    )
    assert source_url("Spanish").endswith(
        "/Spanish/kaikki.org-dictionary-Spanish.jsonl.gz"
    )


# --- the store: when the copy answers and when Wiktionary is asked ---------------------------


def _fresh(monkeypatch, statuses, rows=None, started=None):
    for state in (
        wiktionary_store._ready,
        wiktionary_store._checked,
        wiktionary_store._started,
    ):
        state.clear()
    monkeypatch.setattr(
        wiktionary_store, "get_settings", lambda: SimpleNamespace(local_wiktionary=True)
    )

    async def status(codes):
        return {code: statuses[code] for code in codes if code in statuses}

    async def words(codes, word):
        return {
            code: (rows or {})[code, word]
            for code in codes
            if (code, word) in (rows or {})
        }

    async def start(language):
        (started if started is not None else []).append(language)

    monkeypatch.setattr(wiktionary_store, "_status", status)
    monkeypatch.setattr(wiktionary_store, "_rows", words)
    monkeypatch.setattr(wiktionary_store, "_start", start)


def _done():
    return SimpleNamespace(
        status="done", started_at=datetime.now(UTC), finished_at=datetime.now(UTC)
    )


def test_a_loaded_language_is_answered_from_the_copy(monkeypatch):
    import json

    rows = {
        ("es", "cuando"): json.dumps(
            _sections(_entry("cuando", "conj", {"glosses": ["when"]}))
        )
    }
    _fresh(monkeypatch, {"es": _done()}, rows)
    kept, payload = asyncio.run(wiktionary_store.page("cuando", "es"))
    assert kept and dictionary.parse_wiktionary(payload, "es").meaning == "when"
    # A word that is not in the copy is not in Wiktionary: nothing more is asked.
    assert asyncio.run(wiktionary_store.page("xyzzy", "es")) == (True, None)


def test_a_language_not_loaded_yet_starts_loading_and_asks_wiktionary(monkeypatch):
    started = []
    _fresh(monkeypatch, {}, started=started)
    assert asyncio.run(wiktionary_store.page("cuando", "es")) == (False, None)
    assert asyncio.run(wiktionary_store.page("casa", "es")) == (False, None)
    assert started == ["es"]  # once, however many words are looked up meanwhile


def test_a_loading_in_progress_is_left_alone_and_a_dead_one_is_started_again(
    monkeypatch,
):
    started = []
    running = SimpleNamespace(
        status="running", started_at=datetime.now(UTC), finished_at=None
    )
    _fresh(monkeypatch, {"es": running}, started=started)
    assert asyncio.run(wiktionary_store.page("cuando", "es")) == (False, None)
    assert started == []
    dead = SimpleNamespace(
        status="running",
        started_at=datetime.now(UTC) - timedelta(hours=4),
        finished_at=None,
    )
    _fresh(monkeypatch, {"es": dead}, started=started)
    asyncio.run(wiktionary_store.page("cuando", "es"))
    assert started == ["es"]


def test_norwegian_waits_for_all_three_files(monkeypatch):
    started = []
    _fresh(monkeypatch, {"nb": _done(), "no": _done()}, started=started)
    assert asyncio.run(wiktionary_store.page("hus", "no")) == (False, None)
    assert started == ["no"]


def test_languages_with_their_own_dictionary_are_not_kept(monkeypatch):
    _fresh(monkeypatch, {})
    for language in ("ja", "zh", "ko"):
        assert asyncio.run(wiktionary_store.page("x", language)) == (False, None)


def test_a_database_that_cannot_be_read_leaves_the_word_to_wiktionary(monkeypatch):
    _fresh(monkeypatch, {})

    async def broken(codes):
        raise RuntimeError("no such table")

    monkeypatch.setattr(wiktionary_store, "_status", broken)
    assert asyncio.run(wiktionary_store.page("cuando", "es")) == (False, None)


def test_a_stress_mark_is_no_part_of_the_word_pointed_at():
    sections = _sections(
        {
            "word": "города",
            "pos": "noun",
            "lang_code": "ru",
            "senses": [
                {
                    "glosses": ["genitive singular of го́род (górod)"],
                    "form_of": [{"word": "го́род"}],
                }
            ],
        }
    )
    entry = dictionary.parse_wiktionary(
        wiktextract.page(sections, "ru", "Russian"), "ru"
    )
    assert entry.points_to == ("город",)


def test_a_description_before_the_meaning_is_not_the_meaning():
    assert (
        _read(
            _entry(
                "el",
                "article",
                {"glosses": ["masculine singular definite article; the"]},
            )
        ).meaning
        == "the"
    )
    assert (
        _read(
            _entry("que", "conj", {"glosses": ["indicates reason; because, for"]})
        ).meaning
        == "because, for"
    )
    # A meaning that only has such a word in it stays whole.
    assert _read(
        _entry("de", "prep", {"glosses": ["of; 's; used after the thing owned"]})
    ).meaning.startswith("of")
    assert (
        _read(_entry("pronombre", "noun", {"glosses": ["pronoun"]})).meaning
        == "pronoun"
    )


def test_a_form_that_gives_the_other_words_meaning_has_that_meaning():
    entry = _read(
        _entry(
            "er",
            "verb",
            {"glosses": ["present of være (“to be”)"], "form_of": [{"word": "være"}]},
        )
    )
    assert entry.meaning == "to be"
    assert entry.dictionary_form == "være"


def test_a_contraction_has_the_meaning_written_after_its_two_words():
    def contraction(word, gloss, base):
        return _read(
            _entry(
                word, "contraction", {"glosses": [gloss], "alt_of": [{"word": base}]}
            )
        )

    assert (
        contraction(
            "vom", "contraction of von + dem, literally “from the, of the”", "von"
        ).meaning
        == "from the, of the"
    )
    assert (
        contraction("im", "contraction of in + dem; in the", "in").meaning == "in the"
    )
    # A word of its own, not a form of the first of the two to learn in its place.
    assert (
        contraction(
            "al", "contraction of a + el, literally “at the, to the”", "a"
        ).dictionary_form
        is None
    )


def test_a_words_page_says_each_thing_once():
    said = dictionary.distinct_senses(
        [
            "when",
            "when (at what time); when, whenever, every time (of regular occurrences); when",
            "to reach",
        ]
    )
    assert said == "when; whenever, every time (of regular occurrences); to reach"
    assert (
        dictionary.distinct_senses(
            ["only, just", "bare, naked", "only, merely, just; but; if; as long as"]
        )
        == "only, just; bare, naked; merely; but; if; as long as"
    )
    assert (
        dictionary.distinct_senses(["to go, walk", "to walk, go; to work"])
        == "to go, walk; to work"
    )
    # A comma inside brackets does not divide a sense.
    assert dictionary._pieces("bare, naked (of a person, a tree)") == [
        "bare",
        "naked (of a person, a tree)",
    ]


def test_a_words_page_leaves_out_other_words_written_the_same():
    def entry(meaning, form=None, others=()):
        return dictionary.WordEntry(
            meaning=meaning,
            dictionary_form=form,
            source="x",
            alternatives=tuple(others),
        )

    # "når": checked by hand, then the dictionary's own entry, then the verb it is also a form of.
    nar = entry(
        "when",
        others=[entry("when (at what time); whenever"), entry("to reach", form="nå")],
    )
    assert dictionary.same_word_meanings(nar, "når", "no") == [
        "when",
        "when (at what time); whenever",
    ]
    # A form keeps what is said of its own word: "vendo" as a form of "ver", not of "vender".
    vendo = entry(
        "to see",
        form="ver",
        others=[entry("to sell", form="vender"), entry("to look", form="ver")],
    )
    assert dictionary.same_word_meanings(vendo, "vendo", "es") == ["to see", "to look"]
    kami = entry("paper", others=[entry("god"), entry("hair")])
    assert dictionary.same_word_meanings(kami, "かみ", "ja") == ["paper"]
    # "bare" checked by hand names itself as its dictionary form; the entry beside it does not.
    bare = entry(
        "only, just",
        form="bare",
        others=[entry("bare, naked", form="bar"), entry("merely; but")],
    )
    assert dictionary.same_word_meanings(bare, "bare", "no") == [
        "only, just",
        "merely; but",
    ]
