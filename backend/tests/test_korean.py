"""Korean words as they are sung, read back to the word the dictionary lists."""

import asyncio
from urllib.parse import unquote

import httpx
import pytest

from app.services import dictionary
from app.services.dictionary import CHECKED_BY_HAND
from app.services.korean import (
    NounReading,
    VerbReading,
    likely_first,
    noun_readings,
    verb_readings,
)

PAGE = "https://en.wiktionary.org/api/rest_v1/page/definition/"


def lemmas(word: str) -> list[str]:
    return [reading.lemma for reading in verb_readings(word)]


# Each line: forms as they are sung, and the dictionary form every one of them is a form of.
SUNG = """
먹어 먹어요 먹었어 먹었어요 먹는 먹은 먹을 먹고 먹지만 먹으면 먹으니까 먹을게 먹을까 먹습니다 먹자 먹잖아: 먹다
가요 갔어 갔어요 간다 가는 갈게 갈까 가면 가니까 가서 가도 가야 가고 가지만 갑니다 가자 가잖아: 가다
사랑해 사랑해요 사랑했어 사랑했어요 사랑하는 사랑한 사랑할 사랑할게 사랑합니다 사랑하니까 사랑하면 사랑해서 사랑해도: 사랑하다
더워 더워요 더운 더우면 더웠어: 덥다
아름다워 아름다운 아름다웠던: 아름답다
도와 도와줘 도와줄게: 돕다
들어 들어요 들었어 들으면 들은 들을게: 듣다
걸어 걸었어 걸으면 걸은: 걷다
나아 나았어 나으면 나은: 낫다
지어 지었어 지은 지을: 짓다
몰라 몰라요 몰랐어 모르는 모를: 모르다
불러 불러요 불렀어 부르는: 부르다
따라 따라와 따랐어: 따르다
써 써요 썼어 쓰는 쓸게: 쓰다
아파 아파요 아팠어 아픈: 아프다
예뻐 예뻐요 예뻤어 예쁜: 예쁘다
알아 알아요 알았어 아는 아니까 압니다 알면 알지만: 알다
울어 울었어 우는 우니까 울면 울지마 울고: 울다
그래 그래요 그랬어 그런 그러면 그렇게: 그렇다
어때 어때요 어떤: 어떻다
하얘 하얀: 하얗다
봐 봐요 봤어 보는 본 볼게 보면 보고싶어: 보다
와 와요 왔어 오는 온 올게 오면: 오다
줘 줘요 줬어 주는 준 줄게: 주다
돼 돼요 됐어 되는 된 될: 되다
마셔 마셔요 마셨어 마시는 마신: 마시다
기다려 기다려요 기다렸어 기다리는 기다릴게: 기다리다
보여 보여요 보였어 보이는: 보이다
하겠어 하겠습니다 했겠지: 하다
모르겠어 모르겠어요: 모르다
하세요 하셨어요 하십시오: 하다
읽으세요: 읽다
계세요: 계시다
안아줘 안아줄게 안아봐: 안다
해봐 해줘 해버렸어 하지마 하지않아: 하다
돌아와 돌아왔어 돌아올게: 돌아오다
있어 있어요 있었어 있는 있을 있잖아 있으면: 있다
없어 없어요 없었어 없는 없을 없잖아: 없다
좋아 좋아요 좋았어 좋은 좋을 좋잖아: 좋다
싶어 싶어요 싶었어 싶은: 싶다
말라고 말자 말아: 말다
살아 살았어 사는 사니 살면 삽니다: 살다
"""


def test_a_verb_as_it_is_sung_is_read_back_to_its_dictionary_form() -> None:
    for line in SUNG.strip().split("\n"):
        forms, lemma = line.split(": ")
        for form in forms.split():
            assert lemma in lemmas(form), f"{form} is a form of {lemma}, and was read as {lemmas(form)}"


def test_the_reading_that_covers_most_of_the_word_comes_first() -> None:
    # 돌아서 is 돌아서다 (to turn around) before it is 돌다 (to turn) with 아서.
    assert lemmas("돌아서")[0] == "돌아서다" and "돌다" in lemmas("돌아서")
    assert lemmas("사랑했어요")[0] == "사랑하다"
    assert verb_readings("사랑했어요")[0].size == 2  # the stem's 하 is inside 했: the ending takes up 어요
    sizes = [reading.size for reading in verb_readings("돌아와")]
    assert sizes == sorted(sizes)


def test_only_a_korean_word_is_read() -> None:
    assert verb_readings("love") == [] and noun_readings("love") == []
    assert verb_readings("") == [] and noun_readings("") == []
    assert verb_readings("사랑해!") == []
    assert verb_readings("가" * 13) == []
    assert "가다" not in lemmas("가다")  # the dictionary form is no form of itself


def test_a_change_only_some_verbs_go_through_is_not_guessed_for_the_others() -> None:
    assert "돋다" not in lemmas("돌아")  # only 듣다, 걷다 and a few more turn ㄷ into ㄹ
    assert "핏다" not in lemmas("피어")  # only 낫다, 짓다 and a few more lose ㅅ
    assert "집다" not in lemmas("지워")  # 집다 keeps its ㅂ: 지워 is 지우다
    assert "지우다" in lemmas("지워")
    assert "가늘다" not in lemmas("가는데")  # no ㄹ is put back onto 느
    assert all(not lemma.endswith(("느다", "으다")) or lemma == "모으다" for lemma in lemmas("먹는") + lemmas("먹은"))


def test_a_noun_is_read_without_its_particle() -> None:
    assert noun_readings("사랑을") == [NounReading("사랑", "을", 1)]
    assert noun_readings("거리에서")[0] == NounReading("거리", "에서", 2)
    assert NounReading("나", "란", 1) in noun_readings("나란")
    assert noun_readings("그대여")[0] == NounReading("그대", "여", 1)


def test_the_vowel_that_joins_a_particle_to_a_consonant_is_not_counted() -> None:
    # 사랑이야 and 친구야 are the same particle, on a word that ends in a consonant and a vowel.
    assert noun_readings("사랑이야")[0] == NounReading("사랑", "이야", 1)
    assert noun_readings("친구야") == [NounReading("친구", "야", 1)]
    assert NounReading("사랑", "이란", 1) in noun_readings("사랑이란")
    # 길이야 is 길 (a road) with 이야 before it is 길이 (length) with 야.
    assert choose("길이야", {"길": False, "길이": False}) == ["길", "길이"]


def test_a_particle_follows_the_sound_before_it() -> None:
    # 말 ends in a consonant, where the particle would be 이라고: 말라고 is a verb's form.
    assert all(reading.stem != "말" for reading in noun_readings("말라고"))
    assert [reading.stem for reading in noun_readings("길로")] == ["길"]
    assert noun_readings("집으로")[0] == NounReading("집", "으로", 2)
    assert all(reading.stem != "집" for reading in noun_readings("집로"))  # after ㅂ it is 으로


def test_a_particle_shortened_onto_the_word_is_read() -> None:
    assert noun_readings("우린") == [NounReading("우리", "ㄴ", 1)]  # 우리는
    assert noun_readings("노랠") == [NounReading("노래", "ㄹ", 1)]  # 노래를
    # No noun ends in 느 or 르: 여는 is 열다, and never "여느" with ㄴ.
    assert [reading.stem for reading in noun_readings("여는")] == ["여"]
    assert [reading.stem for reading in noun_readings("부를")] == ["부"]


def test_i_before_the_subject_particle_is_written_another_way() -> None:
    # "I" is 내가: 나가 is the verb 나가다, to go out.
    assert noun_readings("나가") == []
    assert [reading.stem for reading in noun_readings("너가")] == ["너"]


def choose(word: str, pages: dict[str, bool]) -> list[str]:
    """The readings in the order to believe them, given the words the dictionary has
    (True for a verb or adjective)."""
    nouns = [reading for reading in noun_readings(word) if reading.stem in pages]
    verbs = [reading for reading in verb_readings(word) if pages.get(reading.lemma)]
    return [reading.lemma if isinstance(reading, VerbReading) else reading.stem for reading in likely_first(nouns, verbs)]


def test_the_reading_that_covers_more_of_the_word_is_believed_first() -> None:
    # 사랑하고 is 사랑하다 with 고 before it is 사랑 with 하고.
    assert choose("사랑하고", {"사랑": False, "사랑하다": True})[0] == "사랑하다"
    # 고기를 is 고기 (meat) with 를 before it is 고다 (to boil down) with 기를.
    assert choose("고기를", {"고기": False, "고다": True})[0] == "고기"
    assert choose("자라고", {"자": False, "자라다": True})[0] == "자라다"


def test_a_verb_comes_before_a_noun_that_covers_as_much() -> None:
    assert choose("가지는", {"가지": False, "가지다": True}) == ["가지다", "가지"]
    assert choose("기대도", {"기대": False, "기대다": True}) == ["기대다", "기대"]


def test_a_noun_of_one_syllable_does_not_stand_beside_a_verb() -> None:
    # The dictionary has a page for nearly every syllable: 우는 is 울다, to cry.
    assert choose("우는", {"우": False, "울다": True}) == ["울다"]
    assert choose("가는", {"가": False, "가다": True, "갈다": True}) == ["가다", "갈다"]
    # Without a verb to read it as, the noun stands.
    assert choose("꿈을", {"꿈": False}) == ["꿈"]
    # A few are sung with a particle as well, and are kept for the line to choose.
    assert choose("안은", {"안": False, "안다": True}) == ["안다", "안"]
    assert choose("거는", {"거": False, "걸다": True}) == ["걸다", "거"]


def test_a_noun_sung_all_the_time_comes_before_the_verb_written_like_it() -> None:
    assert choose("비는", {"비": False, "비다": True, "빌다": True}) == ["비", "비다", "빌다"]
    assert choose("숨을", {"숨": False, "숨다": True}) == ["숨", "숨다"]
    assert choose("다린", {"다리": False, "다리다": True})[0] == "다리"


def test_a_pronoun_with_its_particle_is_nothing_else() -> None:
    assert choose("나를", {"나": False, "나르다": True}) == ["나"]  # not 나르다, to carry
    assert choose("우린", {"우리": False, "우리다": True}) == ["우리"]  # not 우리다, to steep
    assert choose("다신", {"다시": False, "다시다": True, "달다": True}) == ["다시"]
    assert "널다" not in lemmas("너니까")  # "because it is you"
    # A verb made of the word itself is another matter: 노래하고 is 노래하다, to sing.
    assert choose("노래하고", {"노래": False, "노래하다": True})[0] == "노래하다"
    assert choose("나하고", {"나": False}) == ["나"]


def test_a_particle_shortened_onto_the_word_gives_way() -> None:
    assert choose("배운", {"배우": False, "배우다": True}) == ["배우다"]  # learned, and no actor
    assert choose("오길", {"오": False, "오기": False, "오다": True}) == ["오다"]
    assert choose("해만", {"해": False, "해마": False}) == ["해"]  # only the sun, and no seahorse
    assert choose("얘긴", {"얘기": False}) == ["얘기"]
    # 엄만 is mum, sung all the time, and not the syllable 엄 with 만 (only).
    assert choose("엄만", {"엄": False, "엄마": False})[0] == "엄마"


def test_of_two_verbs_written_alike_the_one_sung_more_comes_first() -> None:
    assert choose("갈게", {"가다": True, "갈다": True}) == ["가다", "갈다"]
    assert choose("사니", {"사다": True, "살다": True}) == ["살다", "사다"]
    assert choose("들어", {"듣다": True, "들다": True}) == ["듣다", "들다"]


def test_the_verb_under_an_honorific_is_a_guess_to_fall_back_on() -> None:
    assert choose("사랑하신", {"사랑하다": True}) == ["사랑하다"]
    # 시 is as often part of the word: 도신 is 도시 (the city) with ㄴ, 마신 is 마시다.
    assert choose("도신", {"도시": False, "돌다": True}) == ["도시"]
    assert choose("마신", {"마시다": True, "말다": True}) == ["마시다"]
    assert choose("가세요", {"가다": True, "갈다": True})[0] == "가다"
    assert choose("계세요", {"계시다": True}) == ["계시다"]


# --- the look-up --------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def the_dictionary_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    """What was checked by hand for a word is kept out of these tests."""
    monkeypatch.setattr(dictionary, "fixed_meaning", lambda word, language: None)


def link(word: str) -> str:
    return f'<a rel="mw:WikiLink" href="/wiki/{word}" title="{word}">{word}</a>'


def page(*parts: tuple[str, list[str]], language: str = "Korean", key: str = "ko") -> dict:
    return {
        key: [
            {"partOfSpeech": part, "language": language, "definitions": [{"definition": text} for text in definitions]}
            for part, definitions in parts
        ]
    }


def verb(*senses: str) -> dict:
    return page(("Verb", list(senses)))


def noun(*senses: str) -> dict:
    return page(("Noun", list(senses)))


class Dictionary:
    """Stands in for the dictionary: a page by its title, and the one question of which
    titles it has a page for. Remembers what it was asked.

    ``redirects``: titles the dictionary files under another word. Their page reads as that
    word's, and only the question says which word it is."""

    def __init__(
        self,
        pages: dict[str, dict],
        *,
        redirects: dict[str, str] | None = None,
        busy: bool = False,
        filed_as_verbs: set[str] | None = None,
    ) -> None:
        self.pages = pages
        self.redirects = redirects or {}
        self.busy = busy
        self.filed_as_verbs = filed_as_verbs
        self.read: list[str] = []
        self.questions: list[list[str]] = []

    def _is_verb(self, title: str) -> bool:
        if self.filed_as_verbs is not None:
            return title in self.filed_as_verbs
        parts = {entry["partOfSpeech"] for entry in self.pages[title].get("ko", [])}
        return title.endswith("다") and bool(parts & {"Verb", "Adjective"})

    async def get(self, url: str, params: dict | None = None, headers: dict | None = None, **_):
        request = httpx.Request("GET", url)
        if url == dictionary.WIKTIONARY_API_URL:
            titles = params["titles"].split("|")
            self.questions.append(titles)
            if self.busy:
                return httpx.Response(429, request=request)
            assert params["clcategories"] == "Category:Korean verbs|Category:Korean adjectives"
            assert params["redirects"] == "1"
            sent_on = [{"from": title, "to": self.redirects[title]} for title in titles if title in self.redirects]
            answer = [
                {"title": title, "categories": [{"title": "Category:Korean verbs"}]}
                if title in self.pages and self._is_verb(title)
                else {"title": title}
                if title in self.pages
                else {"title": title, "missing": True}
                for title in dict.fromkeys(self.redirects.get(title, title) for title in titles)
            ]
            query = {"redirects": sent_on, "pages": answer} if sent_on else {"pages": answer}
            return httpx.Response(200, json={"batchcomplete": True, "query": query}, request=request)
        title = unquote(url.removeprefix(PAGE))
        self.read.append(title)
        title = self.redirects.get(title, title)
        if title not in self.pages:
            return httpx.Response(404, request=request)
        return httpx.Response(200, json=self.pages[title], request=request)


def look_up(pages: Dictionary, word: str):
    return asyncio.run(dictionary._lookup_wiktionary(pages, word, "ko"))


def test_a_verb_as_it_is_sung_is_answered_with_its_dictionary_form() -> None:
    pages = Dictionary({"사랑하다": verb("to " + link("love"))})
    entry = look_up(pages, "사랑했어요")
    assert (entry.meaning, entry.dictionary_form, entry.form_of) == ("to love", "사랑하다", "form of 사랑하다")
    # One question of which words there are, and one page read: the form has none of its own.
    assert len(pages.questions) == 1 and pages.questions[0][0] == "사랑했어요" and "사랑하다" in pages.questions[0]
    assert pages.read == ["사랑하다"]


def test_a_word_the_dictionary_lists_as_it_is_sung_is_answered_from_its_own_page() -> None:
    pages = Dictionary({"사랑": noun(link("love")), "사랑하다": verb("to " + link("love"))})
    entry = look_up(pages, "사랑")
    assert (entry.meaning, entry.dictionary_form) == ("love", None)
    assert pages.read == ["사랑"]
    # A page of its own comes before any reading: 기대 is the noun, though 기대다 is a verb.
    pages = Dictionary({"기대": noun(link("expectation")), "기대다": verb("to " + link("lean"))})
    assert look_up(pages, "기대").meaning == "expectation"
    # And the dictionary form itself is its own page.
    assert look_up(Dictionary({"가다": verb("to " + link("go"))}), "가다").dictionary_form is None


def test_a_noun_is_answered_without_its_particle() -> None:
    pages = Dictionary({"낭만": noun(link("romance"))})
    entry = look_up(pages, "낭만을")
    assert (entry.meaning, entry.dictionary_form) == ("romance", "낭만")
    shortened = look_up(Dictionary({"노래": noun(link("song"))}), "노랠")
    assert (shortened.meaning, shortened.dictionary_form) == ("song", "노래")


def test_two_verbs_written_alike_are_both_kept_for_the_line_to_choose() -> None:
    pages = Dictionary({"듣다": verb("to " + link("hear")), "들다": verb("to " + link("hold"))})
    entry = look_up(pages, "들어")
    assert (entry.meaning, entry.dictionary_form) == ("to hear", "듣다")
    assert [(other.meaning, other.dictionary_form) for other in entry.alternatives] == [("to hold", "들다")]


def test_a_reading_that_covers_less_of_the_word_is_not_kept_beside_the_first() -> None:
    pages = Dictionary({"돌아오다": verb("to " + link("return")), "돌다": verb("to " + link("turn"))})
    entry = look_up(pages, "돌아와")
    assert (entry.meaning, entry.dictionary_form, entry.alternatives) == ("to return", "돌아오다", ())
    assert pages.read == ["돌아오다"]


def test_a_verb_is_believed_before_a_syllable_that_has_a_page() -> None:
    pages = Dictionary({"우": noun(link("right")), "울다": verb("to " + link("cry"))})
    entry = look_up(pages, "우는")
    assert (entry.meaning, entry.dictionary_form, entry.alternatives) == ("to cry", "울다", ())


def test_a_pronoun_with_its_particle_is_not_read_as_a_verb() -> None:
    pages = Dictionary({"나": page(("Pronoun", [link("I"), link("me")])), "나르다": verb("to " + link("carry"))})
    entry = look_up(pages, "나를")
    assert (entry.meaning, entry.dictionary_form, entry.alternatives) == ("I; me", "나", ())


def test_a_form_the_dictionary_files_under_its_verb_is_answered_with_that_verb() -> None:
    # 가세요 leads to the page of 가다. Read by its title alone, the page does not say so.
    pages = Dictionary({"가다": verb("to " + link("go"))}, redirects={"가세요": "가다"})
    entry = look_up(pages, "가세요")
    assert (entry.meaning, entry.dictionary_form, entry.form_of) == ("to go", "가다", "form of 가다")
    assert pages.read == ["가다"]


def test_a_form_filed_under_one_verb_can_be_a_form_of_another_sung_more() -> None:
    # 푸는 is filed under 푸다 (to scoop), and is sung as 풀다 (to untie, to solve).
    pages = Dictionary(
        {"푸다": verb("to " + link("scoop")), "풀다": verb("to " + link("untie"))}, redirects={"푸는": "푸다"}
    )
    entry = look_up(pages, "푸는")
    assert (entry.meaning, entry.dictionary_form) == ("to untie", "풀다")
    assert [other.dictionary_form for other in entry.alternatives] == ["푸다"]


def test_a_form_filed_under_a_verb_its_ending_does_not_lead_to_is_that_verbs() -> None:
    # 갖고 is short for 가지고: only the dictionary knows.
    pages = Dictionary({"가지다": verb("to " + link("have"))}, redirects={"갖고": "가지다"})
    entry = look_up(pages, "갖고")
    assert (entry.meaning, entry.dictionary_form) == ("to have", "가지다")


def test_a_verbs_form_with_a_particle_is_answered_with_the_verb() -> None:
    # 살아도: 살아 is filed under 살다, so this is no noun "살아" with 도.
    pages = Dictionary({"살다": verb("to " + link("live"))}, redirects={"살아": "살다"})
    entry = look_up(pages, "살아도")
    assert (entry.meaning, entry.dictionary_form, entry.alternatives) == ("to live", "살다", ())


def test_a_title_sent_on_to_another_spelling_is_answered_under_that_spelling() -> None:
    pages = Dictionary({"웃-": page(("Prefix", [link("upper")]))}, redirects={"웃": "웃-"})
    entry = look_up(pages, "웃")
    assert (entry.meaning, entry.dictionary_form) == ("upper", "웃-")


def test_a_page_with_nothing_korean_on_it_is_no_answer() -> None:
    english = page(("Noun", [link("something")]), language="English", key="en")
    pages = Dictionary({"우는": english, "울다": verb("to " + link("cry"))})
    assert look_up(pages, "우는").dictionary_form == "울다"


def test_a_page_with_no_verb_on_it_is_not_what_the_word_is_a_form_of() -> None:
    # Filed as a verb, and the page has none to show: the next reading is taken.
    pages = Dictionary(
        {"가지마다": noun(link("every branch")), "가다": verb("to " + link("go"))},
        filed_as_verbs={"가지마다", "가다"},
    )
    entry = look_up(pages, "가지마")
    assert (entry.meaning, entry.dictionary_form) == ("to go", "가다")


def test_a_verb_that_is_another_spelling_is_answered_with_the_verb_it_names() -> None:
    another = (
        '<span class="form-of-definition use-with-mention">alternative form of <span class="form-of-definition-link">'
        f'<i class="Kore mention" lang="ko">{link("바라다")}</i></span></span>'
    )
    pages = Dictionary({"바래다": verb(another), "바라다": verb("to " + link("wish"))})
    entry = look_up(pages, "바랬어")
    assert (entry.meaning, entry.dictionary_form) == ("to wish", "바라다")


def test_a_dictionary_form_checked_by_hand_gives_its_checked_meaning(monkeypatch: pytest.MonkeyPatch) -> None:
    checked = {"있다": ("to be, to exist; to have", None)}
    monkeypatch.setattr(dictionary, "fixed_meaning", lambda word, language: checked.get(word))
    pages = Dictionary({"있다": page(("Adjective", ["to be " + link("present")]), ("Verb", ["to " + link("stay")]))})
    entry = look_up(pages, "있었어")
    assert (entry.meaning, entry.source, entry.dictionary_form) == ("to be, to exist; to have", CHECKED_BY_HAND, "있다")


def test_a_word_no_reading_is_found_for_has_no_answer() -> None:
    pages = Dictionary({})
    assert look_up(pages, "라라라") is None
    assert pages.read == []


def test_the_dictionary_is_asked_once_which_words_it_has_and_reads_few_pages() -> None:
    pages = Dictionary({"하다": verb("to " + link("do"))})
    assert look_up(pages, "해버렸어요").dictionary_form == "하다"
    assert len(pages.questions) == 1 and len(pages.questions[0]) == len(set(pages.questions[0])) <= 50
    assert len(pages.read) <= dictionary.MAX_KOREAN_PAGES


def test_a_busy_dictionary_is_an_error_not_a_word_with_no_meaning() -> None:
    pages = Dictionary({"사랑하다": verb("to " + link("love"))}, busy=True)
    with pytest.raises(httpx.HTTPStatusError):
        look_up(pages, "사랑했어요")


def test_a_word_with_a_page_is_still_answered_when_the_question_is_not() -> None:
    pages = Dictionary({"사랑": noun(link("love"))}, busy=True)
    assert look_up(pages, "사랑").meaning == "love"


def test_a_word_in_other_letters_is_looked_up_as_it_was() -> None:
    pages = Dictionary({"love": noun(link("love"))})
    assert look_up(pages, "love").meaning == "love"
    assert pages.questions == []


def test_a_form_checked_by_hand_keeps_its_meaning_under_a_particle(monkeypatch: pytest.MonkeyPatch) -> None:
    # 하지 has a page of its own, for the summer solstice. Sung, it is 하다 (to do) with 지,
    # and 하지는 is that with 는 on it.
    checked = {"하지": ("to do", "하다")}
    monkeypatch.setattr(dictionary, "fixed_meaning", lambda word, language: checked.get(word))
    pages = Dictionary({"하지": noun(link("summer solstice")), "하다": verb(link("do"))})
    found = look_up(pages, "하지는")
    assert (found.meaning, found.dictionary_form, found.source) == ("to do", "하다", dictionary.CHECKED_BY_HAND)
    assert [other.meaning for other in found.alternatives] == ["summer solstice"]


def test_the_verb_forms_the_dictionary_files_as_another_word_are_checked_by_hand() -> None:
    from app.services.word_overrides import fixed_meaning

    # 보지 마 is "do not look", 바람이 불어 "the wind blows", 잘 지내 "keep well": the pages
    # written this way are a vulgar noun, the French language and a dialect word.
    assert fixed_meaning("보지", "ko") == ("to see, to look at", "보다")
    assert fixed_meaning("불어", "ko") == ("to blow", "불다")
    assert fixed_meaning("지내", "ko") == ("to spend time, to get along", "지내다")
    # 가야 해 is "must go" and no ancient kingdom, 해가 지면 "when the sun sets" and no sheet of paper.
    assert fixed_meaning("가야", "ko") == ("to go", "가다")
    assert fixed_meaning("지면", "ko") == ("to lose; to fall, to set", "지다")
    # Where both words are sung, both are given.
    assert fixed_meaning("가면", "ko") == ("if one goes (form of 가다); mask", None)


def test_what_was_checked_by_hand_for_the_sung_form_still_comes_first(monkeypatch: pytest.MonkeyPatch) -> None:
    checked = {"가요": ("go, let's go (form of 가다); pop song", None)}
    monkeypatch.setattr(dictionary, "fixed_meaning", lambda word, language: checked.get(word))
    pages = Dictionary({"가요": noun(link("song"))})

    async def run():
        return await dictionary.lookup_entry(pages, "가요", "ko")

    assert asyncio.run(run()).meaning == "go, let's go (form of 가다); pop song"
