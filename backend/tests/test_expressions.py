import asyncio

from app.services import expressions
from app.services.expressions import clean_expressions, expression_around, line_expressions

LINE = "Y ahora, hablamos muy de vez en cuando"


def test_an_expression_is_found_where_it_stands_in_the_line() -> None:
    found = clean_expressions(LINE, [{"text": "de vez en cuando", "meaning": "occasionally."}])
    assert [(item.text, item.meaning) for item in found] == [("de vez en cuando", "occasionally")]
    assert LINE[found[0].start : found[0].end] == "de vez en cuando"


def test_what_the_model_invents_is_dropped() -> None:
    answers = [
        {"text": "de cuando en vez", "meaning": "occasionally"},  # not in the line
        {"text": "cuando", "meaning": "when"},  # one word
        {"text": LINE, "meaning": "the whole line"},  # the line itself
        {"text": "muy de", "meaning": "x" * 80},  # no short meaning
        {"text": "ahora", "meaning": 5},
        "nonsense",
    ]
    assert clean_expressions(LINE, answers) == ()
    assert clean_expressions(LINE, None) == ()


def test_part_of_a_longer_word_is_not_an_expression() -> None:
    assert clean_expressions("Tal vezes no", [{"text": "tal vez", "meaning": "maybe"}]) == ()


def test_a_word_inside_an_expression_gets_it_and_a_word_outside_does_not() -> None:
    found = clean_expressions(LINE, [{"text": "de vez en cuando", "meaning": "occasionally"}])
    cuando = LINE.index("cuando")
    assert expression_around(found, cuando, cuando + 6).meaning == "occasionally"
    muy = LINE.index("muy")
    assert expression_around(found, muy, muy + 3) is None
    # Selecting the whole expression is a phrase of its own, not a part of one.
    assert expression_around(found, found[0].start, found[0].end) is None


def test_a_line_is_asked_once_and_an_unanswered_line_again(monkeypatch) -> None:
    calls = []

    async def answer(system_prompt, user_prompt, what):
        calls.append(user_prompt["lyric_line"])
        return None if len(calls) == 1 else {"expressions": [{"text": "de vez en cuando", "meaning": "occasionally"}]}

    monkeypatch.setattr(expressions, "_ask_json", answer)
    expressions._cache.clear()
    assert asyncio.run(line_expressions(LINE, "And now", "es")) == ()
    assert len(asyncio.run(line_expressions(LINE, "And now", "es"))) == 1
    assert len(asyncio.run(line_expressions(LINE, "And now", "es"))) == 1
    assert len(calls) == 2


def test_a_word_of_an_expression_is_explained_by_the_expression(monkeypatch) -> None:
    from app.routers import lyrics
    from app.services.word_alignment import MarkedTranslation

    shown = "And now, we talk only very occasionally"

    async def no_entry(word, language):
        return None

    async def marks(line, start, end, language):
        if line[start:end] == "de vez en cuando":
            at = shown.index("occasionally")
            return MarkedTranslation(text=shown, spans=((at, at + len("occasionally")),))
        return MarkedTranslation(text=shown, spans=())

    async def found(line, translation, language):
        return clean_expressions(line, [{"text": "de vez en cuando", "meaning": "occasionally"}])

    async def when(word, language, context=None):
        return "when"

    monkeypatch.setattr(lyrics, "lookup_word", no_entry)
    monkeypatch.setattr(lyrics, "align_selection", marks)
    monkeypatch.setattr(lyrics, "line_expressions", found)
    monkeypatch.setattr(lyrics, "translate_word", when)

    def ask(word, prefix):
        body = lyrics.WordMatchRequest(language="es", word=word, line=LINE, prefix=prefix, translation=shown)
        return asyncio.run(lyrics.match_word_in_translation(body, None))

    answer = ask("cuando", "Y ahora, hablamos muy de vez en ")
    assert answer.meaning == "occasionally (de vez en cuando)"
    assert answer.expression == "de vez en cuando"
    assert [shown[item.start : item.end] for item in answer.highlights] == ["occasionally"]

    outside = ask("ahora", "Y ")
    assert outside.expression is None
