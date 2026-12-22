"""How a Wiktionary page is read. The answers here are cut down from real ones: the sweep of
the most common words found each of these shapes giving a wrong meaning."""

import asyncio

import httpx
import pytest

from app.services import dictionary
from app.services.dictionary import parse_wiktionary

PAGE = "https://en.wiktionary.org/api/rest_v1/page/definition/"


@pytest.fixture(autouse=True)
def the_dictionary_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests are of how a page is read: what was checked by hand for a word is kept
    out of them, so a word that is given a checked meaning later does not change them."""
    monkeypatch.setattr(dictionary, "fixed_meaning", lambda word, language: None)


def link(word: str) -> str:
    return f'<a rel="mw:WikiLink" href="/wiki/{word}" title="{word}">{word}</a>'


def mention(word: str, language: str, gloss: str | None = None) -> str:
    """The word a form points at, the way the dictionary marks it."""
    quoted = (
        ' <span class="mention-gloss-paren annotation-paren">(</span><span class="mention-gloss-double-quote">“</span>'
        f'<span class="mention-gloss">{gloss}</span><span class="mention-gloss-double-quote">”</span>'
        '<span class="mention-gloss-paren annotation-paren">)</span>'
        if gloss
        else ""
    )
    return (
        f'<span class="form-of-definition-link"><i class="Latn mention" lang="{language}">'
        f'<a rel="mw:WikiLink" href="/wiki/{word}#X" title="{word}">{word}</a></i>{quoted}</span>'
    )


def form_of(text: str, word: str, language: str, gloss: str | None = None, after: str = "") -> str:
    return f'<span class="form-of-definition use-with-mention" about="#mwt1">{text} {mention(word, language, gloss)}</span>{after}'


def described(text: str) -> str:
    return f'<span class="use-with-mention" about="#mwt2" typeof="mw:Transclusion">{text}</span>'


def page(key: str, language: str, *parts: tuple[str, list[str]]) -> dict:
    return {
        key: [
            {"partOfSpeech": part, "language": language, "definitions": [{"definition": text} for text in definitions]}
            for part, definitions in parts
        ]
    }


LETTER_D = (
    described(f"The name of the {link('Latin script')} letter <i class=\"Latn mention\" lang=\"es\">{link('D')}</i>.")
    + '<link rel="mw:PageProp/Category" href="./Category:es:Latin_letter_names#DE">'
)


def test_the_word_comes_before_the_letter_it_also_names() -> None:
    # Spanish "de" was "The name of the Latin script letter D."
    entry = parse_wiktionary(page("es", "Spanish", ("Noun", [LETTER_D]), ("Preposition", [link("of"), link("from")])), "es")
    assert entry.meaning == "of; from"
    assert entry.glosses == ("of", "from")


def test_a_page_that_is_only_a_letter_still_says_so() -> None:
    entry = parse_wiktionary(page("fr", "French", ("Letter", [described("The twelfth letter of the French alphabet.")])), "fr")
    assert entry.meaning == "The twelfth letter of the French alphabet."
    assert not entry.only_points


def test_a_form_that_carries_its_meaning_gives_it() -> None:
    # French "les": plural of le: the
    les = parse_wiktionary(page("fr", "French", ("Article", [form_of("plural of", "le", "fr", after=": " + link("the"))])), "fr")
    assert (les.meaning, les.dictionary_form, les.form_of) == ("the", "le", "plural of le")
    assert les.points_to == ()
    # Spanish "los": masculine plural of el (“the”)
    los = parse_wiktionary(page("es", "Spanish", ("Article", [form_of("masculine plural of", "el", "es", gloss="the")])), "es")
    assert (los.meaning, los.dictionary_form) == ("the", "el")


def test_a_contraction_is_a_word_of_its_own() -> None:
    # Portuguese "da": contraction of de + a, literally “of/from the”
    markup = (
        '<span class="form-of-definition use-with-mention">contraction of '
        + mention("de", "pt")
        + " + "
        + mention("a", "pt")
        + ', literally <span class="mention-gloss-double-quote">“</span><span class="mention-gloss">of/from the </span>'
        '<span class="mention-gloss-double-quote">”</span></span>'
    )
    entry = parse_wiktionary(page("pt", "Portuguese", ("Contraction", ["", markup])), "pt")
    assert entry.meaning == "of/from the"
    assert entry.dictionary_form is None


def test_a_description_gives_way_to_the_translation_beside_it() -> None:
    # Spanish "el": masculine singular definite article; the
    el = parse_wiktionary(
        page("es", "Spanish", ("Article", [described("masculine singular definite article") + "; " + link("the")])), "es"
    )
    assert el.meaning == "the"
    # German "der": nominative masculine singular definite article, the
    der = parse_wiktionary(
        page("de", "German", ("Article", [described("nominative masculine singular definite article") + ", " + link("the")])),
        "de",
    )
    assert der.meaning == "the"
    # Italian "di" has the translation written after its description.
    di = parse_wiktionary(
        page("it", "Italian", ("Preposition", [described("used to indicate possession") + "; " + link("of") + "; " + link("'s")])),
        "it",
    )
    assert di.first_sense == "of"
    # A description with nothing beside it is all there is to say.
    only = parse_wiktionary(page("es", "Spanish", ("Particle", [described("introduces a question")])), "es")
    assert only.meaning == "introduces a question"


def test_style_sheets_and_empty_labels_leave_no_text_behind() -> None:
    # German "in" came out as the text of a style sheet.
    markup = (
        '<style data-mw-deduplicate="TemplateStyles:r1">.mw-parser-output .object-usage-tag{font-style:italic}</style>'
        '<span class="usage-label-sense" about="#mwt3"></span> [with dative] ' + link("in") + ", " + link("inside")
    )
    entry = parse_wiktionary(page("de", "German", ("Preposition", [markup])), "de")
    assert entry.meaning == "in, inside"


def test_norwegian_is_found_where_the_dictionary_files_it() -> None:
    # Both written forms of Norwegian arrive under "other", beside every language without a code.
    payload = {
        "other": [
            {"partOfSpeech": "Conjunction", "language": "Old Norse", "definitions": [{"definition": link("also")}]},
            {"partOfSpeech": "Conjunction", "language": "Norwegian Nynorsk", "definitions": [{"definition": link("og")}]},
            {"partOfSpeech": "Conjunction", "language": "Norwegian Bokmål", "definitions": [{"definition": link("and")}]},
        ],
        "sv": [{"partOfSpeech": "Conjunction", "language": "Swedish", "definitions": [{"definition": "and (old spelling)"}]}],
    }
    assert parse_wiktionary(payload, "no").meaning == "and"
    assert parse_wiktionary(payload, "sv").meaning == "and (old spelling)"
    assert parse_wiktionary(payload, "da") is None
    # With no Bokmål entry, Nynorsk answers.
    del payload["other"][2]
    assert parse_wiktionary(payload, "no").meaning == "og"


def test_the_list_under_inflection_of_is_one_pointer() -> None:
    # German "den": "inflection of der:" with its forms listed under it, and again one by one.
    forms = '<span class="form-of-definition use-with-mention">accusative masculine singular</span>'
    head = (
        '<span class="form-of-definition use-with-mention" about="#mwt4">inflection of '
        + mention("der", "de")
        + f':</span><span about="#mwt4"> </span><ol about="#mwt4"><li>{forms}</li><li>{forms}</li></ol>'
    )
    entry = parse_wiktionary(page("de", "German", ("Article", [head, forms, forms])), "de")
    assert entry.meaning == "inflection of der"
    assert entry.only_points and entry.points_to == ("der",)


def test_notes_under_a_table_are_not_meanings() -> None:
    # Russian "я": the notes under its table of forms arrive as definitions.
    entry = parse_wiktionary(
        page(
            "ru",
            "Russian",
            ("Letter", [described("The thirty-third letter of the Russian alphabet, written in the Cyrillic script.")]),
            (
                "Pronoun",
                [
                    link("I") + ' <span class="mention-gloss-paren">(</span><span class="mention-gloss">first-person '
                    'singular subject pronoun</span><span class="mention-gloss-paren">)</span>',
                    "The prepositional case is never used without a preposition.",
                    "Instrumental forms ending in -ю are either dated, poetic, or dialectal.",
                ],
            ),
        ),
        "ru",
    )
    assert entry.first_sense == "I"
    assert "prepositional" not in entry.meaning.split("; ")[0]
    assert "letter" not in entry.meaning
    # The first line under a part of speech is always a definition, however it is written.
    only = parse_wiktionary(page("ru", "Russian", ("Particle", ["Used to mark a question in formal speech."])), "ru")
    assert only.meaning == "Used to mark a question in formal speech"
    # A definition that opens with its meaning is one too: Norwegian "jeg".
    jeg = parse_wiktionary(
        page(
            "other",
            "Norwegian Bokmål",
            ("Pronoun", [link("I") + "; the first-person singular personal pronoun, used by a speaker to refer to themselves."]),
            ("Noun", [link("self"), link("I") + "; the first-person pronoun, said of a narrator in a book."]),
        ),
        "no",
    )
    assert jeg.first_sense == "I"
    assert jeg.glosses == ("I", "self")  # what is said about the word is left out, and "I" is said once


def test_a_closing_full_stop_is_dropped_from_a_meaning() -> None:
    entry = parse_wiktionary(page("other", "Norwegian Bokmål", ("Numeral", ["one; the cardinal number 1.", "such a; what a."])), "no")
    assert entry.meaning == "one; such a; what a"
    assert parse_wiktionary(page("fr", "French", ("Noun", ["cats, dogs, etc."])), "fr").meaning == "cats, dogs, etc."
    assert parse_wiktionary(page("fr", "French", ("Noun", ["the U.S."])), "fr").meaning == "the U.S."


class Pages:
    """Stands in for the dictionary: answers by page title, and remembers what was asked."""

    def __init__(self, pages: dict[str, dict | int]) -> None:
        self.pages = pages
        self.asked: list[str] = []
        self.headers: list[dict] = []

    async def get(self, url: str, headers: dict | None = None, **_):
        from urllib.parse import unquote

        title = unquote(url.removeprefix(PAGE))
        self.asked.append(title)
        self.headers.append(headers or {})
        answer = self.pages.get(title, 404)
        request = httpx.Request("GET", url)
        if isinstance(answer, int):
            return httpx.Response(answer, request=request)
        return httpx.Response(200, json=answer, request=request)


def look_up(pages: Pages, word: str, language: str):
    # The page as it is read, before any meaning checked by hand is put in front of it.
    return asyncio.run(dictionary._lookup_wiktionary(pages, word, language))


def test_a_page_that_only_names_another_word_is_answered_with_that_word() -> None:
    pages = Pages(
        {
            "chats": page("fr", "French", ("Noun", [form_of("plural of", "chat", "fr")])),
            "chat": page("fr", "French", ("Noun", [link("cat")])),
        }
    )
    entry = look_up(pages, "chats", "fr")
    assert (entry.meaning, entry.dictionary_form, entry.form_of) == ("cat", "chat", "plural of chat")
    assert pages.asked == ["chats", "chat"]


def test_a_form_of_two_words_keeps_both_for_the_line_to_choose() -> None:
    # Portuguese "vendo": seeing (ver), and I sell (vender).
    pages = Pages(
        {
            "vendo": page(
                "pt",
                "Portuguese",
                ("Verb", [form_of("gerund of", "ver", "pt"), form_of("first-person singular present indicative of", "vender", "pt")]),
            ),
            "ver": page("pt", "Portuguese", ("Verb", ["to " + link("see")])),
            "vender": page("pt", "Portuguese", ("Verb", ["to " + link("sell")])),
        }
    )
    entry = look_up(pages, "vendo", "pt")
    assert (entry.meaning, entry.dictionary_form, entry.form_of) == ("to see", "ver", "gerund of ver")
    assert [(other.meaning, other.dictionary_form) for other in entry.alternatives] == [("to sell", "vender")]
    assert dictionary.entry_for_line(entry, None, "I sell flowers by the road").dictionary_form == "vender"
    assert dictionary.entry_for_line(entry, None, "Seeing you again").dictionary_form == "ver"


def test_a_form_listed_before_the_words_own_meaning_is_followed_and_the_meaning_kept() -> None:
    # German "die" is first a form of "der" (the), and further down "which, who".
    pages = Pages(
        {
            "die": page(
                "de",
                "German",
                ("Article", [form_of("nominative/accusative singular feminine of", "der", "de")]),
                ("Pronoun", [link("which") + "; " + link("who")]),
            ),
            "der": page("de", "German", ("Article", [described("definite article") + ", " + link("the")])),
        }
    )
    entry = look_up(pages, "die", "de")
    assert (entry.meaning, entry.dictionary_form) == ("the", "der")
    assert [other.meaning for other in entry.alternatives] == ["which; who"]
    assert dictionary.entry_for_line(entry, None, "The one who knows").meaning == "which; who"


def test_a_words_own_meaning_stays_first_and_the_word_it_is_a_form_of_is_kept_beside_it() -> None:
    # French "porte" is a door, and a form of "porter" (to carry).
    third = "third-person singular present indicative of"
    pages = Pages(
        {
            "porte": page("fr", "French", ("Noun", [link("door")]), ("Verb", [form_of(third, "porter", "fr")])),
            "porter": page("fr", "French", ("Verb", ["to " + link("carry") + ", to " + link("wear")])),
        }
    )
    entry = look_up(pages, "porte", "fr")
    assert (entry.meaning, entry.dictionary_form) == ("door", None)
    assert [(other.meaning, other.dictionary_form, other.form_of) for other in entry.alternatives] == [
        ("to carry, to wear", "porter", f"{third} porter")
    ]
    assert pages.asked == ["porte", "porter"]
    # The line it is sung in says which one it is.
    assert dictionary.entry_for_line(entry, "wears", "She wears a red dress").dictionary_form == "porter"
    assert dictionary.entry_for_line(entry, None, "Knocking on your door").dictionary_form is None
    assert dictionary.entry_for_line(entry, None, "Nothing to go by").meaning == "door"


def test_another_spelling_waits_behind_the_words_own_forms() -> None:
    # Norwegian "kan": a superseded spelling of "khan" is listed before "present of kunne".
    pages = Pages(
        {
            "kan": page(
                "other",
                "Norwegian Bokmål",
                ("Noun", [form_of("superseded spelling of", "khan", "nb")]),
                ("Verb", [form_of("present of", "kunne", "nb", gloss="to be able to")]),
            ),
        }
    )
    entry = look_up(pages, "kan", "no")
    assert (entry.meaning, entry.dictionary_form) == ("to be able to", "kunne")
    assert pages.asked == ["kan"]  # its meaning is on the page: nothing more to ask
    # Where another spelling is all the page has, it is followed like any other form.
    pages = Pages(
        {
            "colour": page("fr", "French", ("Noun", [form_of("obsolete spelling of", "couleur", "fr")])),
            "couleur": page("fr", "French", ("Noun", [link("colour")])),
        }
    )
    assert look_up(pages, "colour", "fr").meaning == "colour"


def test_a_pointer_whose_word_cannot_be_found_stays_as_it_is() -> None:
    pages = Pages({"chats": page("fr", "French", ("Noun", [form_of("plural of", "chat", "fr")]))})
    entry = look_up(pages, "chats", "fr")
    assert entry.meaning == "plural of chat"
    assert entry.only_points


def test_a_page_too_long_to_be_one_page_is_read_where_the_language_was_moved() -> None:
    # "a" holds only English: the other languages are on "a/languages A to L" and "... M to Z".
    english = page("en", "English", ("Article", ["one"]))
    pages = Pages(
        {
            "a": english,
            "a/languages M to Z": page("es", "Spanish", ("Preposition", [link("to")])),
            "a/languages A to L": page("it", "Italian", ("Preposition", [link("in") + ", " + link("at")])),
        }
    )
    assert look_up(pages, "a", "es").meaning == "to"
    assert pages.asked == ["a", "a/languages M to Z"]
    assert look_up(pages, "a", "it").meaning == "in, at"
    # Longer words are never split up this way, so nothing more is asked for them.
    pages = Pages({"casa": english})
    assert look_up(pages, "casa", "es") is None
    assert pages.asked == ["casa", "Casa"]


def test_a_word_with_its_article_joined_on_is_found_without_it() -> None:
    pages = Pages({"amour": page("fr", "French", ("Noun", [link("love")]))})
    entry = look_up(pages, "l’amour", "fr")
    assert (entry.meaning, entry.dictionary_form) == ("love", "amour")
    assert pages.asked == ["l'amour", "amour"]
    # Only where the language writes them joined: Spanish has no such words.
    pages = Pages({})
    assert look_up(pages, "l'amor", "es") is None
    assert pages.asked == ["l'amor", "L'amor"]
    # A short word after the apostrophe is one too: "n'a" is "a", a form of "avoir".
    pages = Pages({"a": page("fr", "French", ("Verb", [form_of("third-person singular present indicative of", "avoir", "fr")])),
                   "avoir": page("fr", "French", ("Verb", ["to " + link("have")]))})
    assert look_up(pages, "n'a", "fr").meaning == "to have"


def test_a_name_written_without_its_capital_is_found() -> None:
    pages = Pages({"France": page("fr", "French", ("Proper noun", [link("France")]))})
    assert look_up(pages, "france", "fr").meaning == "France"
    assert pages.asked == ["france", "France"]


def test_notes_that_are_not_part_of_a_meaning_are_left_out() -> None:
    style = '<style data-mw-deduplicate="TemplateStyles:r1">.mw-parser-output .defdate{font-size:smaller}</style>'
    pages = Pages(
        {
            # French "aller": the grammar it takes, in square brackets after the meaning.
            "aller": page("fr", "French", ("Verb", ["to " + link("go") + " [<i>with</i> <b>à</b> <small>‘to a location’</small>]"])),
            # French "mois": when the word was first written down.
            "mois": page("fr", "French", ("Noun", [link("month") + f' {style}<span class="defdate">[from c. 1100]</span>'])),
            # French "dès": a gap to fill is part of the meaning.
            "dès": page("fr", "French", ("Preposition", [link("from") + " […] onward"])),
            # Spanish "muy": a question the editors ask each other, before the meaning.
            "muy": page(
                "es",
                "Spanish",
                (
                    "Adverb",
                    [
                        '<span class="maintenance-line">(<span id="rfv-sense-notice-es-"></span>Can we '
                        + link("verify")
                        + "<sup>(+)</sup> this sense?)</span> "
                        + form_of("apocopic form of", "mucho", "es")
                        + "; "
                        + link("very")
                    ],
                ),
            ),
        }
    )
    assert look_up(pages, "aller", "fr").meaning == "to go"
    assert look_up(pages, "mois", "fr").meaning == "month"
    assert look_up(pages, "dès", "fr").meaning == "from … onward"
    very = look_up(pages, "muy", "es")
    # The short form a word takes before another is a word of its own, not a form to learn.
    assert (very.meaning, very.dictionary_form) == ("very", None)


def test_what_stands_in_brackets_does_not_make_a_meaning_a_pointer() -> None:
    pages = Pages(
        {
            # French "mon": a remark that happens to end "... of gender".
            "mon": page(
                "fr",
                "French",
                ("Determiner", [link("my") + " (used to qualify masculine nouns and vowel-initial words regardless of gender)"]),
            ),
            # Spanish "bien": the remark names the word it comes from.
            "bien": page("es", "Spanish", ("Adverb", [link("well") + " (adverbial form of <i>bueno</i>)"])),
            # French "ne": a remark with a semicolon in it is still one sense.
            "ne": page(
                "fr",
                "French",
                ("Particle", [link("not") + " (used alone to negate a verb, now chiefly with only a few verbs; see usage notes)", "no"]),
            ),
        }
    )
    mine = look_up(pages, "mon", "fr")
    assert (mine.first_sense, mine.only_points, mine.points_to) == ("my", False, ())
    well = look_up(pages, "bien", "es")
    assert (well.first_sense, well.points_to) == ("well", ())
    assert pages.asked == ["mon", "bien"]  # nothing to follow
    no = look_up(pages, "ne", "fr")
    assert (no.first_sense, len(no.glosses)) == ("not", 2)


def test_a_meaning_after_a_comma_is_read_and_more_description_is_not() -> None:
    pages = Pages(
        {
            # Spanish "tu": "apocopic form of tuyo, your".
            "tu": page("es", "Spanish", ("Determiner", [form_of("apocopic form of", "tuyo", "es") + ", " + link("your")])),
            "tus": page("es", "Spanish", ("Determiner", [form_of("plural of", "tu", "es")])),
            "bel": page("fr", "French", ("Adjective", [form_of("masculine singular of", "beau", "fr") + ", used before a vowel"])),
            "beau": page("fr", "French", ("Adjective", [link("beautiful")])),
        }
    )
    yours = look_up(pages, "tu", "es")
    assert (yours.meaning, yours.dictionary_form, yours.only_points) == ("your", None, False)
    assert pages.asked == ["tu"]
    plural = look_up(pages, "tus", "es")
    assert (plural.meaning, plural.dictionary_form) == ("your", "tu")
    fine = look_up(pages, "bel", "fr")
    assert (fine.meaning, fine.dictionary_form) == ("beautiful", "beau")


def test_a_sense_that_runs_on_is_cut_between_its_parts() -> None:
    long = (
        link("water")
        + ", a liquid that is transparent, colorless, odorless, and tasteless in its pure form, the primary "
        "constituent of lakes, rivers, seas, and oceans"
    )
    pages = Pages({"eau": page("fr", "French", ("Noun", [long, link("rain")]))})
    entry = look_up(pages, "eau", "fr")
    assert entry.glosses == ("water", "rain")
    assert len(entry.first_sense) <= dictionary.LONGEST_SENSE
    # One long part cannot be cut: it stays, for the sweep to name.
    assert dictionary.fitting("x" * 80) == "x" * 80
    assert dictionary.fitting("he, him, masculine personal third person subject and disjunctive pronoun") == "he, him"
    # What only explains the parts before it is left off as well.
    long_being = "to be, especially a quality that is intrinsic or not expected to change, as opposed to estar"
    assert dictionary.fitting(long_being) == "to be"
    assert dictionary.fitting("a short one, the rest of it") == "a short one, the rest of it"


def test_the_dictionary_is_told_who_is_asking() -> None:
    # Wikimedia holds callers that do not say who they are to a few requests a minute.
    pages = Pages({"amour": page("fr", "French", ("Noun", [link("love")]))})
    look_up(pages, "amour", "fr")
    agent = pages.headers[0]["User-Agent"]
    assert agent.startswith("MimicLyrics/") and "(" in agent


def test_a_busy_dictionary_is_an_error_not_a_missing_word() -> None:
    pages = Pages({"amour": 429})
    try:
        look_up(pages, "amour", "fr")
    except httpx.HTTPStatusError as refused:
        assert refused.response.status_code == 429
    else:
        raise AssertionError("a refused request must not read as: no such word")


def test_a_form_of_a_form_is_followed_one_step_further() -> None:
    # German "dies": another form of "dieses", which is itself only a form of "dieser".
    pages = Pages(
        {
            "dies": page("de", "German", ("Pronoun", [form_of("alternative form of", "dieses", "de")])),
            "dieses": page("de", "German", ("Pronoun", [form_of("nominative neuter singular of", "dieser", "de")])),
            "dieser": page("de", "German", ("Pronoun", [link("this") + ", " + link("that")])),
        }
    )
    entry = look_up(pages, "dies", "de")
    assert (entry.meaning, entry.dictionary_form, entry.form_of) == ("this, that", "dieser", "form of dieser")
    assert pages.asked == ["dies", "dieses", "dieser"]
    # Two steps and no more, and never round in a circle.
    chain = {
        "a1": page("de", "German", ("Noun", [form_of("plural of", "b1", "de")])),
        "b1": page("de", "German", ("Noun", [form_of("plural of", "c1", "de")])),
        "c1": page("de", "German", ("Noun", [form_of("plural of", "d1", "de")])),
        "d1": page("de", "German", ("Noun", [link("end")])),
    }
    pages = Pages(chain)
    assert look_up(pages, "a1", "de").meaning == "plural of b1"
    assert pages.asked == ["a1", "b1", "c1"]
    circle = Pages(
        {
            "x1": page("de", "German", ("Noun", [form_of("plural of", "y1", "de")])),
            "y1": page("de", "German", ("Noun", [form_of("plural of", "x1", "de")])),
        }
    )
    assert look_up(circle, "x1", "de").meaning == "plural of y1"
    assert circle.asked == ["x1", "y1"]


def described(text: str) -> str:
    """A description written in place of a translation, as the dictionary marks one."""
    return f'<span class="use-with-mention">{text}</span>'


def test_a_translation_beside_a_description_is_the_meaning() -> None:
    pages = Pages(
        {
            # Italian "essere": "Used as a copula. to be", then a description with nothing beside it.
            "essere": page(
                "it",
                "Italian",
                ("Verb", [described("Used as a copula.") + " to " + link("be"), described("Denotes absolute time.")]),
                ("Noun", [link("being")]),
            ),
            # German "haben": the translation stands in brackets after the description.
            "haben": page(
                "de",
                "German",
                ("Verb", [described("forms the perfect aspect") + " (" + link("have") + ") [<i>with</i> past participle]"]),
            ),
            # German "eigentlich": the description heads a list of senses, which follow on their own.
            "eigentlich": page(
                "de",
                "German",
                (
                    "Adverb",
                    [
                        described("Used to frame a statement as being a more truthful description")
                        + " <ol><li>" + link("really") + ", " + link("actually") + "</li></ol>",
                        link("really") + ", " + link("actually"),
                    ],
                ),
            ),
            # A word with nothing but a description keeps it: better than no meaning at all.
            "zwar": page("de", "German", ("Adverb", [described("Signals a following contrary clause")])),
        }
    )
    # A sentence about the word is no meaning where the page has meanings: "Denotes absolute time".
    being = look_up(pages, "essere", "it")
    assert being.glosses == ("to be", "being")
    assert look_up(pages, "haben", "de").meaning == "have"
    assert look_up(pages, "eigentlich", "de").glosses == ("really, actually",)
    assert look_up(pages, "zwar", "de").meaning == "Signals a following contrary clause"


def test_a_meaning_does_not_open_with_a_capital() -> None:
    # "To have" is how some pages write it: on a card it is "to have".
    page = {"sv": [{"partOfSpeech": "Verb", "language": "Swedish", "definitions": [
        {"definition": 'To <a href="/wiki/have">have</a>; to <a href="/wiki/possess">possess</a>'},
        {"definition": "A point where two things meet"},
    ]}]}
    entry = parse_wiktionary(page, "sv")
    assert entry.glosses == ("to have; to possess", "a point where two things meet")
    # A name keeps its capital, and so does a word that is not the start of a sentence.
    names = {"sv": [{"partOfSpeech": "Proper noun", "language": "Swedish", "definitions": [
        {"definition": "The Netherlands"}, {"definition": "Sweden"}, {"definition": "I"},
    ]}]}
    assert parse_wiktionary(names, "sv").glosses == ("The Netherlands", "Sweden", "I")


def test_a_description_in_italics_gives_way_to_the_meaning_beside_it() -> None:
    def first(definition: str, language: str = "pt", name: str = "Portuguese") -> str:
        page = {language: [{"partOfSpeech": "Pronoun", "language": name, "definitions": [{"definition": definition}]}]}
        return parse_wiktionary(page, language).first_sense

    assert first('<i>first-person plural objective personal pronoun</i>; <a href="/wiki/us">us</a>') == "us"
    assert first("<i>The nominative case of the third-person plural personal pronoun:</i> they (only people)") == "they (only people)"
    assert first('<i>even ... als</i>: <a href="/wiki/as">as</a> ... <a href="/wiki/as">as</a>') == "as ... as"
    # Italics that are not a description stay part of the meaning.
    assert first("<i>(time)</i> in, after") == "(time) in, after"
    # "see -ci" only sends the reader on: its "see" is no description, and the line no meaning.
    alone = {"fr": [{"partOfSpeech": "Adverb", "language": "French", "definitions": [{"definition": '<i>see</i> <b><span lang="fr">-ci</span></b>'}]}]}
    assert parse_wiktionary(alone, "fr") is None


def test_a_pointer_written_by_hand_gives_way_to_the_meaning_after_it() -> None:
    def first(definition: str) -> str:
        page = {"sv": [{"partOfSpeech": "Adjective", "language": "Swedish", "definitions": [{"definition": definition}]}]}
        return parse_wiktionary(page, "sv").first_sense

    more = (
        'Comparative form of <i><a href="/wiki/mycket">mycket</a></i>, used in construction of '
        '<i>comparative</i> form of certain adjectives; <a href="/wiki/more">more</a>.'
    )
    assert first(more) == "more"
    assert first('dative of <i><a href="/wiki/sie#German">sie</a></i>; <a href="/wiki/them">them</a> (<i>indirect object</i>).') == "them (indirect object)"
    assert first('<i>genitive of the indefinite pronoun</i> <span lang="sv">man</span>; one\'s') == "one\'s"
    assert first('<i>reflexive case of <b>han</b></i>; compare <a href="/wiki/himself">himself</a>') == "himself"
    # A meaning that only happens to hold such words is left whole.
    assert first("a person of note; a celebrity") == "a person of note"
    assert first("the present state of things; now") == "the present state of things"


def test_a_line_about_a_spelling_reform_is_not_a_meaning() -> None:
    page = {"other": [{"partOfSpeech": "Noun", "language": "Norwegian Bokmål", "definitions": [
        {"definition": '<i>form removed with the <a href="/wiki/Wiktionary:ANO">spelling reform of 2005</a>;</i> <i>superseded by</i> <b>åre</b>'},
        {"definition": 'a <a href="/wiki/year">year</a>'},
    ]}]}
    assert parse_wiktionary(page, "no").glosses == ("a year",)


def test_a_gap_between_two_words_stays() -> None:
    from app.services.dictionary import first_sense

    assert first_sense("the...the") == "the...the"
    assert first_sense("as ... as") == "as ... as"
    assert first_sense("from … onward") == "from … onward"
    # A gap left to fill at the end of a part, as the Japanese dictionary writes it, goes.
    assert first_sense("appearing ..., looking ...") == "appearing, looking"
    assert first_sense("... or so, about ...") == "or so, about"


def test_a_word_is_looked_up_as_it_is_written_not_as_the_dictionary_stresses_it() -> None:
    # Russian "города" is the "genitive singular of го́род". The dictionary shows the word
    # with its stress mark, which nobody writes: the page, and the word to learn, is "город".
    def stressed(href: str) -> str:
        return (
            '<span class="form-of-definition use-with-mention">genitive singular of <span class="form-of-definition-link">'
            f'<i class="Cyrl mention" lang="ru"><a rel="mw:WikiLink" href="{href}" title="город">го\u0301род</a></i></span></span>'
        )

    city = page("ru", "Russian", ("Noun", [link("city") + ", " + link("town")]))
    for href in ("/wiki/город#Russian", "/wiki/%D0%B3%D0%BE%D1%80%D0%BE%D0%B4#Russian"):
        pages = Pages({"города": page("ru", "Russian", ("Noun", [stressed(href)])), "город": city})
        entry = look_up(pages, "города", "ru")
        assert (entry.first_sense, entry.dictionary_form) == ("city, town", "город")
        assert pages.asked == ["города", "город"]
    # Written out by hand, with no link to go by: the mark is taken off.
    pages = Pages({"должны": page("ru", "Russian", ("Adjective", ["plural of до\u0301лжен"])), "должен": page("ru", "Russian", ("Adjective", ["must, obliged"]))})
    entry = look_up(pages, "должны", "ru")
    assert (entry.first_sense, entry.dictionary_form) == ("must, obliged", "должен")
    # A short word's page is kept in parts, and the link leads to the part: the word is still "a".
    ad = (
        '<span class="form-of-definition use-with-mention">euphonic form of <span class="form-of-definition-link">'
        '<i class="Latn mention" lang="it"><a rel="mw:WikiLink" href="/wiki/a/languages_A_to_L#Italian" title="a/languages A to L">a</a></i></span></span>'
    )
    pages = Pages({
        "ad": page("it", "Italian", ("Preposition", [ad])),
        "a": page("en", "English", ("Article", ["one"])),
        "a/languages A to L": page("it", "Italian", ("Preposition", ["to, at, in"])),
    })
    entry = look_up(pages, "ad", "it")
    assert (entry.first_sense, entry.dictionary_form) == ("to, at, in", "a")
    # A letter that is written with a mark of its own keeps it.
    pages = Pages({"моей": page("ru", "Russian", ("Pronoun", ["genitive of мой"])), "мой": page("ru", "Russian", ("Pronoun", ["my"]))})
    assert look_up(pages, "моей", "ru").dictionary_form == "мой"


def test_a_form_is_followed_to_the_same_kind_of_word() -> None:
    # A page holds every word written the same. German "seinen" is a form of the "sein" that
    # means "his", and its page opens with the verb: the card said "to be".
    pages = Pages({
        "seinen": page("de", "German", ("Determiner", [form_of("inflection of", "sein", "de")])),
        "sein": page("de", "German", ("Verb", ["to " + link("be")]), ("Determiner", [link("his"), link("its")])),
    })
    entry = look_up(pages, "seinen", "de")
    assert (entry.first_sense, entry.dictionary_form) == ("his", "sein")
    # Danish "har", the most common verb there is, was "garden".
    pages = Pages({
        "har": page("da", "Danish", ("Verb", [form_of("present of", "have", "da")])),
        "have": page("da", "Danish", ("Noun", [link("garden")]), ("Verb", ["to " + link("have")])),
    })
    assert look_up(pages, "har", "da").first_sense == "to have"
    # A participle's word is a verb, also a step further on.
    pages = Pages({
        "stata": page("it", "Italian", ("Participle", [form_of("feminine singular of", "stato", "it")])),
        "stato": page("it", "Italian", ("Noun", [link("state")]), ("Participle", [form_of("past participle of", "essere", "it")])),
        "essere": page("it", "Italian", ("Noun", [link("being")]), ("Verb", ["to " + link("be")])),
    })
    entry = look_up(pages, "stata", "it")
    assert (entry.first_sense, entry.dictionary_form) == ("to be", "essere")
    # A form listed under two parts of speech is either.
    worth = form_of("plural of", "valere", "it")
    pages = Pages({
        "valgono": page("it", "Italian", ("Noun", [worth]), ("Verb", [worth])),
        "valere": page("it", "Italian", ("Adjective", [link("valid")]), ("Verb", ["to be " + link("worth")]), ("Noun", [link("worth")])),
    })
    assert look_up(pages, "valgono", "it").meaning == "to be worth; worth"
    # A pronoun is a determiner too: Italian "mia" stands under Pronoun alone, and is "my"
    # as much as "mine". Each part of the meaning is said once.
    mine = link("mine") + "; the thing belonging to me"
    pages = Pages({
        "mia": page("it", "Italian", ("Pronoun", [form_of("feminine singular of", "mio", "it")])),
        "mio": page("it", "Italian", ("Noun", [link("darling")]), ("Determiner", [link("my")]), ("Pronoun", [link("mine"), mine])),
    })
    assert look_up(pages, "mia", "it").meaning == "my; mine; the thing belonging to me"
    # An adverb made from another kind of word: German "damit" comes from the preposition "mit".
    pages = Pages({
        "damit": page("de", "German", ("Adverb", [form_of("pronominal adverb of", "mit", "de")])),
        "mit": page("de", "German", ("Preposition", [link("with")]), ("Adverb", [link("among")])),
    })
    assert look_up(pages, "damit", "de").first_sense == "with"
    # Where the page has no such part of speech, it is read whole.
    pages = Pages({
        "chats": page("fr", "French", ("Noun", [form_of("plural of", "chat", "fr")])),
        "chat": page("fr", "French", ("Interjection", [link("cat")])),
    })
    assert look_up(pages, "chats", "fr").first_sense == "cat"


def test_a_checked_meaning_goes_by_the_kind_of_word_a_form_is(monkeypatch) -> None:
    # French "son" is checked as "his, her, its; sound", and "sons" is the plural of the noun.
    checked = {"son": "his, her, its; sound", "personne": "nobody, no one"}
    monkeypatch.setattr(dictionary, "fixed_meaning", lambda word, language: (checked[word], None) if word in checked else None)
    his = link("his") + ", " + link("her")
    pages = Pages({
        "sons": page("fr", "French", ("Noun", [form_of("plural of", "son", "fr")])),
        "son": page("fr", "French", ("Determiner", [his]), ("Noun", [link("sound"), link("bran")])),
    })
    entry = look_up(pages, "sons", "fr")
    assert (entry.meaning, entry.dictionary_form) == ("sound", "son")
    # Checked only as another kind of word: the dictionary's own meaning of the noun stands.
    pages = Pages({
        "personnes": page("fr", "French", ("Noun", [form_of("plural of", "personne", "fr")])),
        "personne": page("fr", "French", ("Noun", [link("person")]), ("Pronoun", [link("nobody")])),
    })
    entry = look_up(pages, "personnes", "fr")
    assert (entry.first_sense, entry.dictionary_form) == ("person", "personne")


def test_a_term_of_grammar_is_not_what_a_word_is_a_form_of() -> None:
    # Spanish "está": "second-person singular voseo imperative" mentions the word "voseo".
    voseo = (
        '<span class="form-of-definition use-with-mention">second-person singular <i><span class="Latn" lang="es">'
        '<a rel="mw:WikiLink" href="/wiki/voseo#Spanish" title="voseo">voseo</a></span></i> imperative</span>'
    )
    pages = Pages({
        "está": page("es", "Spanish", ("Verb", [form_of("inflection of", "estar", "es") + ":", voseo])),
        "estar": page("es", "Spanish", ("Verb", ["to " + link("be")])),
        "voseo": page("es", "Spanish", ("Noun", ["the use of vos"])),
    })
    entry = look_up(pages, "está", "es")
    assert (entry.first_sense, entry.dictionary_form, entry.alternatives) == ("to be", "estar", ())
    assert pages.asked == ["está", "estar"]


def test_brackets_inside_brackets_are_one_remark() -> None:
    # Portuguese "primeiro": first (ordinal form of um (“one”)). It was read as a form of "um".
    first = (
        link("first") + ' <span class="mention-gloss-paren">(</span><span class="mention-gloss">ordinal form of '
        '<i class="Latn mention" lang="pt"><a rel="mw:WikiLink" href="/wiki/um#Portuguese" title="um">um</a></i> '
        '<span class="mention-gloss-paren">(</span>“<span class="mention-gloss">one</span>”<span class="mention-gloss-paren">)</span>'
        '</span><span class="mention-gloss-paren">)</span>'
    )
    entry = parse_wiktionary(page("pt", "Portuguese", ("Adjective", [first])), "pt")
    assert (entry.first_sense, entry.only_points, entry.points_to) == ("first", False, ())


def test_a_sense_names_a_word_once() -> None:
    # Italian "molto": a lot of, much, great, many, a lot of, lots of.
    listed = ", ".join([link("a lot of"), link("much"), link("many"), "a lot of", link("lots of")])
    entry = parse_wiktionary(page("it", "Italian", ("Determiner", [listed])), "it")
    assert entry.meaning == "a lot of, much, many, lots of"


def test_lines_on_when_a_word_is_said_are_not_its_meanings() -> None:
    # Portuguese "o" is "the", and then a dozen lines on when "the" is said.
    when = [
        described("(...because it has already been mentioned, is to be completely specified in the same sentence)"),
        described("(used before a noun designating something considered to be unique)"),
    ]
    pages = Pages({
        "a": page("pt", "Portuguese", ("Article", [form_of("feminine singular of", "o", "pt")])),
        "o": page("pt", "Portuguese", ("Article", [link("the"), *when]), ("Pronoun", [link("him") + ", " + link("it")])),
    })
    assert look_up(pages, "o", "pt").meaning == "the; him, it"
    assert look_up(pages, "a", "pt").meaning == "the"


def test_the_editors_shorthand_is_not_part_of_a_meaning() -> None:
    # Italian "anno": year (all senses).
    entry = parse_wiktionary(page("it", "Italian", ("Noun", [link("year") + " (all senses)"])), "it")
    assert entry.meaning == "year"


def test_what_is_said_about_a_word_after_its_translation_is_left_out() -> None:
    # Norwegian "du": every sense is "you", and then a line on whom it is said to.
    you = [
        link("you") + "; the second-person singular personal pronoun",
        link("you") + "; addressing something personified",
        "oh, my, goodness; expressing surprise, delight or relief",
    ]
    entry = parse_wiktionary(page("other", "Norwegian Bokmål", ("Pronoun", you)), "no")
    assert entry.glosses == ("you", "oh, my, goodness")
    assert parse_wiktionary(page("other", "Norwegian Bokmål", ("Proper noun", ["Norway; a country in Scandinavia, Europe"])), "no").meaning == "Norway"
    # A phrase of six words and more is a definition in English, not a translation.
    entry = parse_wiktionary(page("other", "Norwegian Bokmål", ("Noun", ["a furrow; a groove made by a plough", "why; for what reason"])), "no")
    assert entry.glosses == ("a furrow", "why")
    # A second part that translates stays, and so does a line that is only a description.
    kept = ["formerly; used to", "used to form the passive"]
    entry = parse_wiktionary(page("id", "Indonesian", ("Adverb", kept)), "id")
    assert entry.glosses == ("formerly; used to", "used to form the passive")


def test_a_german_word_written_with_ss_is_found_under_its_sharp_s() -> None:
    # Swiss lyrics, and lines in capitals, write "heisst" and "grosse" for "heißt" and "große".
    pages = Pages(
        {
            "heißt": page("de", "German", ("Verb", [form_of("third-person singular present", "heißen", "de")])),
            "heißen": page("de", "German", ("Verb", ["to be called"])),
        }
    )
    entry = asyncio.run(dictionary._lookup_wiktionary(pages, "heisst", "de"))
    assert (entry.meaning, entry.dictionary_form) == ("to be called", "heißen")
    assert pages.asked == ["heisst", "Heisst", "heißt", "heißen"]
    assert "heißt" not in dictionary._wiktionary_candidates("heisst", "nl")
    # A word that has a page as it is written is not asked for twice.
    assert dictionary._wiktionary_candidates("wissen", "de")[0] == "wissen"


def test_what_is_left_where_a_note_was_taken_out_is_tidied() -> None:
    # Finnish "tietää": a note stood between the word and its comma.
    assert parse_wiktionary(page("fi", "Finnish", ("Verb", ["to know , be aware of"])), "fi").meaning == "to know, be aware of"
    # Turkish "olup": square brackets are the editors' stand-in for any word.
    entry = parse_wiktionary(page("tr", "Turkish", ("Verb", ["to be [something] and, to become [something] and"])), "tr")
    assert entry.meaning == "to be (something) and, to become (something) and"


def test_a_bracket_goes_with_the_description_it_held() -> None:
    # Turkish "bana": me, to me, for me (dative of ben), and the bracket stayed open.
    bana = page("tr", "Turkish", ("Pronoun", [f"{link('me')}, to me, for me ({form_of('dative of', 'ben', 'tr')})"]))
    assert parse_wiktionary(bana, "tr").meaning == "me, to me, for me"
    # Russian "период" and "от".
    period = page("ru", "Russian", ("Noun", [f"{link('period')} ({described('all senses')})"]))
    assert parse_wiktionary(period, "ru").meaning == "period"
    of = page("ru", "Russian", ("Preposition", [f"from, since, of ({described('about a time of origin')})"]))
    assert parse_wiktionary(of, "ru").meaning == "from, since, of"
    # A bracket that was closed before the description stays.
    how = page("ru", "Russian", ("Adverb", [f"how (to what degree) ({described('used to indicate surprise')})"]))
    assert parse_wiktionary(how, "ru").meaning == "how (to what degree)"


def test_a_line_that_sends_the_reader_on_is_not_a_meaning() -> None:
    def see(word: str, language: str) -> str:
        return f'<span class="use-with-mention">&#58; see <i class="Kore mention nowrap" lang="{language}">{link(word)}</i> (-x)</span>'

    # Korean "가는": present adnominal of 가다 (“to go”): see -는. It showed "see -는 (-neun)".
    going = page("ko", "Korean", ("Verb", [form_of("present adnominal of", "가다", "ko", gloss="to go", after=see("-는", "ko"))]))
    found = parse_wiktionary(going, "ko")
    assert (found.meaning, found.dictionary_form) == ("to go", "가다")
    # With no meaning beside the word it points at, it only points: "나는" is 나 with a mark.
    me = page("ko", "Korean", ("Pronoun", [form_of("topic-marked form of", "나", "ko", after=see("-은", "ko"))]))
    found = parse_wiktionary(me, "ko")
    assert found.only_points and found.points_to == ("나",)
    # The real answer writes the colon outside the mark.
    go = page("ko", "Korean", ("Verb", [form_of("infinitive of", "가다", "ko", gloss="to go", after=": " + described("see <i class=\"Kore mention\" lang=\"ko\">" + link("가다") + "</i>"))]))
    assert parse_wiktionary(go, "ko").meaning == "to go"
    # A whole definition that only sends the reader on says nothing: Indonesian "non".
    non = page(
        "id",
        "Indonesian",
        ("Noun", [link("miss"), 'see <i class="Latn mention" lang="id">kaum non</i> (“those who would not work with them”)']),
    )
    assert parse_wiktionary(non, "id").meaning == "miss"
    # French "ci" and Korean "같이" write it two more ways.
    here = page("fr", "French", ("Adverb", [link("here"), f'<i>see</i> <b><span class="Latn nowrap" lang="fr">{link("-ci")}</span></b>']))
    assert parse_wiktionary(here, "fr").meaning == "here"
    together = page(
        "ko",
        "Korean",
        ("Adverb", [f"{link('together')} with"]),
        ("Particle", [f'{described("See the entry at")} <i class="Kore mention nowrap" lang="ko">{link("-같이")}</i> (-gachi)']),
    )
    assert parse_wiktionary(together, "ko").meaning == "together with"
    # "see" as English is a meaning, and so is what follows the other word: Spanish "haber".
    look = page("es", "Spanish", ("Verb", [f"{link('see')}, {link('look')}"]))
    assert parse_wiktionary(look, "es").meaning == "see, look"
    must = page("es", "Spanish", ("Verb", [described('see <i class="Latn mention" lang="es">' + link("haber de") + "</i>") + ", to have to, must"]))
    assert parse_wiktionary(must, "es").meaning == "to have to, must"


def test_a_turkish_word_is_put_in_small_letters_the_turkish_way() -> None:
    # Turkish has İ with i, and I with ı. A line of a song starts with a capital.
    assert dictionary._wiktionary_candidates("İçin", "tr") == ["İçin", "için"]
    assert dictionary._wiktionary_candidates("Işık", "tr") == ["Işık", "ışık"]
    assert dictionary._wiktionary_candidates("SENİ", "tr") == ["SENİ", "seni"]
    assert dictionary._wiktionary_candidates("istanbul", "tr") == ["istanbul", "İstanbul"]
    # Every other language keeps the one letter i.
    assert dictionary._wiktionary_candidates("Ich", "de")[:2] == ["Ich", "ich"]
    assert dictionary._wiktionary_candidates("india", "es") == ["india", "India"]


def test_a_checked_turkish_word_is_found_with_its_capital(monkeypatch) -> None:
    from app.services import word_overrides

    known = {"için": ("for; in order to; because of", None), "ışık": ("light", None)}
    monkeypatch.setattr(word_overrides, "checked_meanings", lambda language: known)
    assert word_overrides.fixed_meaning("İçin", "tr") == ("for; in order to; because of", None)
    assert word_overrides.fixed_meaning("IŞIK", "tr") == ("light", None)
    # Every other language keeps the one letter i.
    assert word_overrides.in_small_letters("Ich", "de") == "ich"
    assert word_overrides.with_a_capital("ich", "de") == "Ich"

