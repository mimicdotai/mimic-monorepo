import asyncio

from app.services import korean
from app.services.korean import choose_base, korean_base_forms

NOUN = "==Korean==\n===Noun===\n{{ko-noun}}\n# [[word]]\n"
VERB = "==Korean==\n===Verb===\n{{ko-verb}}\n# to [[walk]]\n"


def test_a_particle_comes_off_when_the_dictionary_knows_the_word_without_it():
    assert choose_base("낭만을", {"낭만": NOUN}) == "낭만"
    assert choose_base("겉모습만", {"겉모습": NOUN}) == "겉모습"
    assert choose_base("거리에서", {"거리": NOUN}) == "거리"


def test_a_word_in_its_own_right_keeps_its_ending():
    assert choose_base("나이", {"나이": NOUN, "나": NOUN}) == "나이"
    assert choose_base("고양이", {"고양이": NOUN}) == "고양이"


def test_a_verb_form_that_ends_like_a_particle_is_left_alone():
    assert choose_base("걸어가", {"걸어": VERB}) == "걸어가"
    assert choose_base("사랑하는", {}) == "사랑하는"
    assert choose_base("사랑하고", {"사랑": NOUN}) == "사랑하고"


def test_all_the_words_are_asked_for_at_once_and_remembered(monkeypatch):
    korean._cache.clear()
    calls: list[list[str]] = []

    async def fake_fetch(titles):
        calls.append(titles)
        return {"여자": NOUN, "시선": NOUN}, set(titles)

    monkeypatch.setattr(korean, "_fetch_all", fake_fetch)
    forms = asyncio.run(korean_base_forms(["여자는", "여자로", "시선이", "봐"]))
    assert forms == {"여자는": "여자", "여자로": "여자", "시선이": "시선", "봐": "봐"}
    assert len(calls) == 1
    assert asyncio.run(korean_base_forms(["여자는"])) == {"여자는": "여자"}
    assert len(calls) == 1


def test_a_dictionary_that_does_not_answer_leaves_the_word_as_sung(monkeypatch):
    korean._cache.clear()

    async def fake_fetch(titles):
        return {}, set()

    monkeypatch.setattr(korean, "_fetch_all", fake_fetch)
    assert asyncio.run(korean_base_forms(["낭만을"])) == {"낭만을": "낭만을"}
    assert korean._cache == {}
