import asyncio

from app.services import dictionary_forms
from app.services.dictionary_forms import base_forms, choose_base

KO_NOUN = "==Korean==\n===Noun===\n{{ko-noun}}\n# [[word]]\n"
KO_VERB = "==Korean==\n===Verb===\n{{ko-verb}}\n# to [[walk]]\n"
KO_PRONOUN = "==Korean==\n===Pronoun===\n{{ko-pronoun}}\n# [[we]]\n"


def test_a_korean_particle_comes_off_when_the_dictionary_knows_the_word_without_it():
    assert choose_base("낭만을", {"낭만": KO_NOUN}) == "낭만"
    assert choose_base("겉모습만", {"겉모습": KO_NOUN}) == "겉모습"
    assert choose_base("거리에서", {"거리": KO_NOUN}) == "거리"


def test_a_word_in_its_own_right_keeps_its_ending():
    assert choose_base("나이", {"나이": KO_NOUN, "나": KO_NOUN}) == "나이"
    assert choose_base("고양이", {"고양이": KO_NOUN}) == "고양이"


def test_a_verb_form_that_ends_like_a_particle_is_left_alone():
    assert choose_base("걸어가", {"걸어": KO_VERB}) == "걸어가"
    assert choose_base("사랑하는", {}) == "사랑하는"
    assert choose_base("사랑하고", {"사랑": KO_NOUN}) == "사랑하고"


def test_a_korean_verb_form_that_looks_like_a_noun_with_a_particle_is_left_alone():
    # 우는 is 울다 (to cry) with 는, though the dictionary has a page for the syllable 우.
    assert choose_base("우는", {"우": KO_NOUN, "울다": KO_VERB}) == "우는"
    assert choose_base("가는", {"가": KO_NOUN, "가다": KO_VERB}) == "가는"
    # 자라고 is 자라다 (to grow) with 고 before it is 자 (a ruler) with 라고.
    assert choose_base("자라고", {"자": KO_NOUN, "자라다": KO_VERB}) == "자라고"
    assert choose_base("가지는", {"가지": KO_NOUN, "가지다": KO_VERB}) == "가지는"
    # Without the verb in the dictionary, the particle comes off as before.
    assert choose_base("가지는", {"가지": KO_NOUN}) == "가지"


def test_a_korean_noun_sung_all_the_time_still_loses_its_particle():
    assert choose_base("비는", {"비": KO_NOUN, "빌다": KO_VERB}) == "비"
    assert choose_base("나를", {"나": KO_PRONOUN, "나르다": KO_VERB}) == "나"


def test_a_particle_shortened_onto_a_korean_word_comes_off():
    assert choose_base("우린", {"우리": KO_PRONOUN}) == "우리"
    assert choose_base("노랠", {"노래": KO_NOUN}) == "노래"
    assert choose_base("배운", {"배우": KO_NOUN, "배우다": KO_VERB}) == "배운"  # learned, and no actor


def test_verbs_are_asked_about_only_for_a_word_that_could_lose_a_particle(monkeypatch):
    dictionary_forms._cache.clear()
    asked: list[str] = []

    async def fake_fetch(titles):
        asked.extend(titles)
        return {"우": KO_NOUN, "울다": KO_VERB}, set(titles)

    monkeypatch.setattr(dictionary_forms, "_fetch_all", fake_fetch)
    assert asyncio.run(base_forms(["우는", "사랑했어요"], "ko")) == {"우는": "우는", "사랑했어요": "사랑했어요"}
    assert "울다" in asked and "우" in asked
    assert [title for title in asked if title.startswith("사랑")] == ["사랑했어요"]
    dictionary_forms._cache.clear()


def test_a_page_that_only_points_at_another_word_gives_that_word():
    finnish = {"talossa": "==Finnish==\n===Noun===\n{{head|fi|noun form}}\n\n# {{infl of|fi|talo||ine|s}}\n"}
    assert choose_base("talossa", finnish, "fi") == "talo"
    turkish = {"gözlerin": "==Turkish==\n===Noun===\n{{head|tr|noun form}}\n\n# {{inflection of|tr|göz||def|gen|p}}\n"}
    assert choose_base("gözlerin", turkish, "tr") == "göz"
    labelled = {"sinua": "==Finnish==\n===Pronoun===\n{{head|fi|pronoun form}}\n\n# {{lb|fi|personal}} {{infl of|fi|sinä||par|s}}\n"}
    assert choose_base("sinua", labelled, "fi") == "sinä"


def test_a_page_with_a_meaning_of_its_own_keeps_the_word():
    page = {
        "aşkın": "==Turkish==\n===Adjective===\n{{tr-adj}}\n\n# [[over]]\n\n===Noun===\n{{head|tr|noun form}}\n\n# {{inflection of|tr|aşk||gen|s}}\n"
    }
    assert choose_base("aşkın", page, "tr") == "aşkın"
    verb = {"juoksen": "==Finnish==\n===Verb===\n{{head|fi|verb form}}\n\n# {{infl of|fi|juosta||1|s|pres|indc}}\n"}
    assert choose_base("juoksen", verb, "fi") == "juoksen"


def test_an_ending_is_taken_off_when_only_the_shorter_word_has_a_page():
    nepali = {"घर": "==Nepali==\n===Noun===\n{{ne-noun}}\n\n# [[house]]\n"}
    assert choose_base("घरमा", nepali, "ne") == "घर"
    turkish = {"yol": "==Turkish==\n===Noun===\n{{tr-noun}}\n\n# [[road]]\n"}
    assert choose_base("yollarda", turkish, "tr") == "yol"


def test_all_the_words_are_asked_for_at_once_and_remembered(monkeypatch):
    dictionary_forms._cache.clear()
    calls: list[list[str]] = []

    async def fake_fetch(titles):
        calls.append(titles)
        return {"여자": KO_NOUN, "시선": KO_NOUN}, set(titles)

    monkeypatch.setattr(dictionary_forms, "_fetch_all", fake_fetch)
    forms = asyncio.run(base_forms(["여자는", "여자로", "시선이", "봐"], "ko"))
    assert forms == {"여자는": "여자", "여자로": "여자", "시선이": "시선", "봐": "봐"}
    assert len(calls) == 1
    assert asyncio.run(base_forms(["여자는"], "ko")) == {"여자는": "여자"}
    assert len(calls) == 1


def test_a_capital_at_the_start_of_a_line_does_not_hide_the_word(monkeypatch):
    dictionary_forms._cache.clear()

    async def fake_fetch(titles):
        return {"evde": "==Turkish==\n===Noun===\n{{head|tr|noun form}}\n\n# {{infl of|tr|ev||loc|s}}\n"}, set(titles)

    monkeypatch.setattr(dictionary_forms, "_fetch_all", fake_fetch)
    assert asyncio.run(base_forms(["Evde", "Merhaba"], "tr")) == {"Evde": "ev", "Merhaba": "Merhaba"}


def test_other_languages_and_an_unanswered_dictionary_leave_the_word_as_sung(monkeypatch):
    dictionary_forms._cache.clear()

    async def fake_fetch(titles):
        return {}, set()

    monkeypatch.setattr(dictionary_forms, "_fetch_all", fake_fetch)
    assert asyncio.run(base_forms(["낭만을"], "ko")) == {"낭만을": "낭만을"}
    assert asyncio.run(base_forms(["casas"], "es")) == {"casas": "casas"}
    assert dictionary_forms._cache == {}


def test_korean_particles_follow_the_sound_before_them():
    from app.services.dictionary_forms import _stems, korean_particle_fits

    # 말 ends in a consonant, where the particle would be 이라고: 말라고 is a verb form.
    assert not korean_particle_fits("말", "라고")
    assert korean_particle_fits("친구", "라고")
    assert korean_particle_fits("사랑", "이라고")
    assert korean_particle_fits("길", "로") and korean_particle_fits("거리", "로")
    assert not korean_particle_fits("집", "로") and not korean_particle_fits("길", "으로")
    assert korean_particle_fits("겉모습", "만")
    assert "말" not in _stems("말라고", "ko")
    assert _stems("낭만을", "ko") == ["낭만"]
