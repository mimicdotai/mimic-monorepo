"""Korean words as they are sung, read back to the word the dictionary lists.

Korean puts its grammar on the end of the word. A noun takes a particle (사랑 + 을), and a
verb is never sung the way the dictionary lists it: 사랑하다 (to love) is sung as 사랑해,
사랑했어요, 사랑하는, 사랑할게, and the ending often changes the verb itself: 듣다 is 들어,
아름답다 is 아름다운, 모르다 is 몰라.

``noun_readings`` takes a particle off, and ``verb_readings`` undoes a verb's ending and
gives the dictionary forms the word could be a form of. Both go only by the shape of the
word, so they also give words that do not exist (가지마 read as "가지마다"): whether there is
such a word is for the dictionary to say. ``likely_first`` puts the readings the dictionary
does have in the order to believe them.
"""

from dataclasses import dataclass

_FIRST_SYLLABLE = 0xAC00
_LEADS = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_VOWELS = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_TAILS = ("", *"ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ")

MAX_READINGS = 10
MAX_WORD_LENGTH = 12  # syllables: longer than any one word of a song


@dataclass(frozen=True)
class NounReading:
    """The word read as a noun with its particle: 사랑을 is 사랑 with 을."""

    stem: str
    particle: str
    size: int  # the syllables of the word that the particle takes up


@dataclass(frozen=True)
class VerbReading:
    """The word read as a form of a verb or adjective: 사랑했어요 is a form of 사랑하다."""

    lemma: str
    size: int  # the syllables of the word that the ending takes up
    weak: bool = False  # a guess to fall back on, when the word can be read no other way


Reading = NounReading | VerbReading


def _cut(syllable: str) -> tuple[str, str, str] | None:
    """A syllable's first consonant, vowel and final consonant, or None for another letter."""
    index = ord(syllable) - _FIRST_SYLLABLE
    if not 0 <= index < 11172:
        return None
    return _LEADS[index // 588], _VOWELS[index % 588 // 28], _TAILS[index % 28]


def _put(lead: str, vowel: str, tail: str = "") -> str:
    return chr(_FIRST_SYLLABLE + _LEADS.index(lead) * 588 + _VOWELS.index(vowel) * 28 + _TAILS.index(tail))


def _with_tail(syllable: str, tail: str) -> str:
    lead, vowel, _ = _cut(syllable)
    return _put(lead, vowel, tail)


def is_korean_word(word: str) -> bool:
    return bool(word) and all(_cut(letter) is not None for letter in word)


# --- a noun and its particle -------------------------------------------------------------------

# Particles written onto the end of a word (사랑 + 을), longest first.
KOREAN_PARTICLES = (
    "에서는", "에게서", "으로는", "이라고", "에서", "에게", "한테", "으로", "이랑", "이란", "이야", "이여", "처럼",
    "까지", "부터", "보다", "마다", "라고", "하고",
    "은", "는", "이", "가", "을", "를", "의", "에", "도", "로", "와", "과", "만", "랑", "란", "야", "여",
)
# Particles that only follow a word ending in a consonant, or only one ending in a vowel.
# "말라고" is therefore no "말" + "라고": after the ㄹ of 말 the particle would be "이라고".
_AFTER_CONSONANT = frozenset({"은", "이", "을", "과", "이랑", "이란", "이야", "이여", "이라고", "으로", "으로는"})
_AFTER_VOWEL = frozenset({"는", "가", "를", "와", "랑", "란", "라고", "야", "여"})
# In these the 이 only joins the particle to a consonant (사랑이야, 친구야), and is not counted
# as taking up the word: 길이야 is 길 (a road) with 이야 before it is 길이 (length) with 야.
_JOINED_BY_I = frozenset({"이랑", "이란", "이야", "이여", "이라고"})
# "I" and the humble "I" change before 가 (내가, 제가): 나가 is the verb 나가다, to go out.
_NEVER_BEFORE_GA = frozenset({"나", "저"})
SHORTENED = ("ㄴ", "ㄹ")  # 는 and 를 as they are written under a word's last syllable


def korean_particle_fits(stem: str, particle: str) -> bool:
    """Whether the particle can follow the word, going by the sound the word ends in."""
    sounds = _cut(stem[-1]) if stem else None
    if sounds is None:
        return True  # not a Korean syllable: nothing to go by
    final = sounds[2]
    if particle in _AFTER_CONSONANT:
        # "으로" is "로" after ㄹ (길로), so it does not follow ㄹ either.
        return final != "" and not (particle.startswith("으로") and final == "ㄹ")
    if particle in _AFTER_VOWEL:
        return final == ""
    if particle == "로":
        return final in ("", "ㄹ")
    return True


def noun_readings(word: str) -> list[NounReading]:
    """The word without its particle, for each particle it could end in."""
    if not is_korean_word(word):
        return []
    readings = [
        NounReading(word[: -len(particle)], particle, len(particle) - (particle in _JOINED_BY_I))
        for particle in KOREAN_PARTICLES
        if word.endswith(particle)
        and len(word) > len(particle)
        and korean_particle_fits(word[: -len(particle)], particle)
        and not (particle == "가" and word[:-1] in _NEVER_BEFORE_GA)
    ]
    lead, vowel, tail = _cut(word[-1])
    if tail in SHORTENED and len(word) > 1 and word[-1] not in "는를은을":
        # 는 and 를 shortened onto the word: 우린 is 우리는, 노랠 is 노래를. No noun ends in
        # 느 or 르, so 여는 and 부를 are not read this way.
        readings.append(NounReading(word[:-1] + _put(lead, vowel), tail, 1))
    return readings


# --- from a verb's form back to its stem --------------------------------------------------------
#
# An ending is put on one of three shapes of the verb, and each is undone in its own way:
#   the plain stem          먹 + 고, 가 + 지만, 알 + 는 (아는: the ㄹ is dropped before ㄴ)
#   the stem with 으         먹 + 으면, 가 + 면, 듣 + 으면 (들으면), 덥 + 으면 (더우면)
#   the 아/어 form           먹어, 가, 해, 와, 써, 더워, 들어, 몰라: alone, or before 서, 도, 요
# A stem is given with whether it is a guess to fall back on: the verb under an honorific.

_Stem = tuple[str, bool]

# Verbs whose ㅂ stays as it is (입어, 입은): 지워 is 지우다, and no form of 집다.
_REGULAR_P = frozenset({"입", "잡", "집", "접", "좁", "씹", "뽑", "업", "꼽"})
# The verbs whose ㄷ turns into ㄹ (듣다: 들어, 들으면; 묻다, to ask: 물어, 물으면).
_T_VERBS = ("듣", "걷", "깨닫", "묻", "싣", "일컫")
# The verbs that lose their ㅅ (낫다: 나아, 나으면; 짓다: 지어, 지은).
_S_VERBS = ("낫", "짓", "잇", "긋", "젓", "붓", "잣")
# 르 verbs that only lose their ㅡ (따라, 들러), where the others double the ㄹ (몰라, 불러).
_PLAIN_REU = frozenset({"따르", "치르", "들르", "다다르", "우러르", "뒤따르", "잇따르"})
# The honorific 시 comes off (사랑하신: 사랑하다), as a guess to fall back on: a song seldom
# speaks that way, and 시 is as often a part of the word (마시다, 다시, 도시).
# These few are a common verb with the honorific every time they are sung.
_HONORIFIC_ONLY = frozenset({"가시", "오시", "하시", "보시", "주시", "되시"})
# Verbs that are honorific in themselves, and take 세요 as the others do with 시: 계세요.
_HONORIFIC_VERBS = ("계시", "주무시", "잡수시", "드시")
_BRIGHT = frozenset("ㅏㅗㅑㅘ")  # after these vowels the ending is 아, after the others 어


def _with_t(base: str) -> list[_Stem]:
    """The stem whose ㄷ became this ㄹ, where there is such a verb: 들 is 듣다."""
    stem = base[:-1] + _with_tail(base[-1], "ㄷ")
    return [(stem, False)] if stem.endswith(_T_VERBS) else []


def _with_s(base: str) -> list[_Stem]:
    """The stem that lost its ㅅ, where there is such a verb: 나 is 낫다."""
    stem = base[:-1] + _with_tail(base[-1], "ㅅ")
    return [(stem, False)] if stem.endswith(_S_VERBS) else []


def _with_l(base: str) -> list[_Stem]:
    """The stem that lost its ㄹ before ㄴ, ㅂ, ㅅ or an ending written under it: 아 is 알다."""
    if base[-1] in "으느":
        return []  # 먹으 and 먹느 are a stem with part of its ending, and no verbs in 을 or 늘
    return [(base[:-1] + _with_tail(base[-1], "ㄹ"), False)]


def _plain(base: str, *, before_n: bool = False) -> list[_Stem]:
    """Stems of a form whose ending stood on the plain stem."""
    stems = [(base, False)]
    if before_n and _cut(base[-1])[2] == "":
        stems += _with_l(base)  # 아는: 알다
    return stems


def _after_eu(base: str) -> list[_Stem]:
    """Stems of what stands before 으 (먹으면), or before 은, 을, 음: it ends in a consonant."""
    tail = _cut(base[-1])[2]
    if tail == "":
        return _with_s(base)  # 나으면, 지은: 낫다, 짓다
    if tail == "ㄹ":
        return _with_t(base)  # a stem in ㄹ takes no 으 (알면), so this ㄹ was a ㄷ: 들으면
    return [(base, False)]


def _open_stems(base: str, *, drops_l: bool, keeps_l: bool = False) -> list[_Stem]:
    """Stems of what stands right before an ending that needs no 으: 가 (가면, 간), 알 (알면),
    아 (아니까: 알다), 더우 (더우면: 덥다), 그러 (그러면: 그렇다).

    ``drops_l``: the ending begins with ㄴ, ㅂ or ㅅ, or is written under the syllable, so a
    stem in ㄹ has lost it. ``keeps_l``: a stem in ㄹ stands whole before it (면, 러, 라고)."""
    lead, vowel, tail = _cut(base[-1])
    if tail == "ㄹ":
        return [(base, False)] if keeps_l else []  # 알면, 놀러
    if tail:
        return []  # after a consonant the ending takes 으
    stems: list[_Stem] = []
    if (lead, vowel) == ("ㅇ", "ㅜ") and len(base) > 1 and _cut(base[-2])[2] == "":
        with_p = base[:-2] + _with_tail(base[-2], "ㅂ")
        if with_p[-1] not in _REGULAR_P:
            stems.append((with_p, False))  # 더우면, 아름다운: 덥다, 아름답다
    stems.append((base, False))
    if drops_l:
        stems += _with_l(base)  # 아니까, 산: 알다, 살다
    if vowel in "ㅏㅓㅑㅕ" and len(base) > 1:
        stems.append((base[:-1] + _with_tail(base[-1], "ㅎ"), False))  # 그러면, 까만: 그렇다, 까맣다
    return stems


def _eu_stems(base: str, *, drops_l: bool, keeps_l: bool = False) -> list[_Stem]:
    """Stems of what stands before an ending that takes 으 after a consonant."""
    stems = _open_stems(base, drops_l=drops_l, keeps_l=keeps_l)
    if base.endswith("으") and len(base) > 1:
        return [*_after_eu(base[:-1]), *stems]  # 먹으면 is 먹다; 모으면 is 모으다
    return stems


def _infinitive(form: str) -> list[_Stem]:
    """Stems of the 아/어 form: 먹어, 가, 해, 와, 써, 더워, 들어, 몰라."""
    lead, vowel, tail = _cut(form[-1])
    if tail:
        return []
    before = form[:-1]
    previous = _cut(before[-1]) if before else None
    stems: list[_Stem] = []

    if lead == "ㅇ" and vowel in "ㅏㅓ" and previous:
        # 아 or 어 written out after the stem.
        if previous[2] == "ㄹ":
            return [*_with_t(before), (before, False)]  # 들어: 듣다, and 들다
        if previous[2]:
            return [(before, False)]  # 먹어, 좋아, 있어
        if (previous[1] in _BRIGHT) != (vowel == "ㅏ"):
            return []  # 아 follows ㅏ and ㅗ, and 어 the rest
        stems += _with_s(before)  # 나아, 지어: 낫다, 짓다 (지다 is 져)
        stems.append((before + "으", False))  # 모아: 모으다
        if previous[1] != vowel and not stems[:-1]:
            stems.append((before, False))  # 피어, 되어, 보아, 뛰어
        return stems
    if lead == "ㅇ" and vowel == "ㅕ" and previous:
        if before[-1] == "하":
            stems.append((before, False))  # 하여
        stems.append((before + "이", False))  # 보여, 죽여, 움직여: 보이다, 죽이다
        return stems

    def same(new_vowel: str) -> str:
        return before + _put(lead, new_vowel)

    if vowel == "ㅏ":
        if lead == "ㄹ" and previous and previous[2] == "ㄹ" and previous[1] in _BRIGHT:
            stems.append((before[:-1] + _with_tail(before[-1], "") + "르", False))  # 몰라: 모르다
        stems.append((form, False))  # 가, 만나, 떠나
        if previous and previous[1] in _BRIGHT and (lead != "ㄹ" or same("ㅡ") in _PLAIN_REU):
            stems.append((same("ㅡ"), False))  # 아파, 바빠, 따라: 아프다, 따르다
    elif vowel == "ㅓ":
        if lead == "ㄹ" and previous and previous[2] == "ㄹ" and previous[1] not in _BRIGHT:
            stems.append((before[:-1] + _with_tail(before[-1], "") + "르", False))  # 불러: 부르다
        if form.endswith("르러") and len(form) > 2:
            stems.append((before, False))  # 이르러, 푸르러
        stems.append((form, False))  # 서, 건너
        if (not previous or previous[1] not in _BRIGHT) and (lead != "ㄹ" or same("ㅡ") in _PLAIN_REU):
            stems.append((same("ㅡ"), False))  # 써, 커, 예뻐, 슬퍼: 쓰다, 예쁘다
    elif vowel == "ㅐ":
        if lead == "ㅎ":
            stems.append((before + "하", False))  # 해, 사랑해
        stems.append((form, False))  # 보내, 지내
        if before:
            stems.append((before + _put(lead, "ㅓ", "ㅎ"), False))  # 그래, 어때: 그렇다, 어떻다
            stems.append((before + _put(lead, "ㅏ", "ㅎ"), False))  # 까매, 빨개: 까맣다
    elif vowel == "ㅒ" and before:
        stems.append((before + _put(lead, "ㅑ", "ㅎ"), False))  # 하얘: 하얗다
    elif vowel == "ㅔ":
        stems.append((form, False))  # 세, 건네
    elif vowel == "ㅕ":
        stems.append((same("ㅣ"), False))  # 마셔, 느껴, 기다려: 마시다
        stems.append((form, False))  # 켜, 펴
    elif vowel == "ㅘ":
        if lead == "ㅇ" and before and before[-1] in "도고":
            stems.append((before[:-1] + _with_tail(before[-1], "ㅂ"), False))  # 도와, 고와: 돕다
        stems.append((same("ㅗ"), False))  # 와, 봐, 돌아와
        if lead == "ㄴ":
            stems.append((before + "놓", False))  # 놔: 놓다
    elif vowel == "ㅝ":
        if lead == "ㅇ" and previous and previous[2] == "":
            with_p = before[:-1] + _with_tail(before[-1], "ㅂ")
            if with_p[-1] not in _REGULAR_P:
                stems.append((with_p, False))  # 더워, 고마워, 아름다워: 덥다
        stems.append((same("ㅜ"), False))  # 줘, 배워, 멈춰
    elif vowel == "ㅙ":
        stems.append((same("ㅚ"), False))  # 돼: 되다
    elif vowel == "ㅞ":
        stems.append((form, False))  # 꿰
    return stems


def _unwrap(stem: str, weak: bool, depth: int = 0) -> list[_Stem]:
    """The stem without what stands between a verb and its ending: the past (했, 먹었), the
    future 겠 and the honorific 시."""
    if depth > 3 or not stem:
        return []
    if stem.endswith("겠") and len(stem) > 1:
        return _unwrap(stem[:-1], weak, depth + 1)  # 하겠: 하다
    lead, vowel, tail = _cut(stem[-1])
    if tail == "ㅆ":
        if stem.endswith("있"):
            return [(stem, weak)]  # 있다, 재미있다
        without = stem[:-1] + _put(lead, vowel)
        return [
            found
            for inner, inner_weak in _infinitive(without)
            for found in _unwrap(inner, weak or inner_weak, depth + 1)
        ]  # 했: 해, 하다
    if stem.endswith("시") and len(stem) > 1:
        sure = stem in _HONORIFIC_ONLY
        plain = [
            found
            for inner, _ in _eu_stems(stem[:-1], drops_l=True)
            for found in _unwrap(inner, weak or not sure, depth + 1)
        ]  # 가시: 가다; 읽으시: 읽다; 아시: 알다
        return plain if sure else [(stem, weak), *plain]  # 마시다, 계시다
    return [(stem, weak)]


# --- the endings --------------------------------------------------------------------------------

# On the plain stem. Those in _BEFORE_N begin with ㄴ, where a stem in ㄹ loses it (아는).
_PLAIN_ENDINGS = (
    "고", "고서", "고는", "곤", "고도", "고야",
    "지", "지만", "지는", "진", "지도", "지를", "죠",
    "자", "자고", "자마자",
    "게", "게끔", "게도",
    "기", "기에", "기엔", "기를", "길", "기가", "기도", "기는", "긴", "기만", "기로", "기까지", "기보다", "길래",
    "거든", "거나", "거라",
    "다", "다가", "다간", "다고", "다는", "단", "다면", "다니", "다며", "다만", "대",
    "던", "던데", "던걸", "던게", "던거", "더라", "더라도", "더니", "던가", "던지",
    "도록",
    "듯", "듯이", "든", "든지",
    "구나", "군",
    "잖아", "잖니", "잖냐",
)
_BEFORE_N = (
    "는", "는데", "는데도", "는지", "는걸", "는게", "는거", "는건", "는것", "는거야", "는줄", "는척", "는대",
    "는구나", "는군", "는가", "는듯",
    "네", "나", "니", "냐", "냐고", "느냐", "느라", "느라고", "노라",
)
# Only after a consonant: after a vowel they are ㅂ니다 and ㄴ다 (갑니다, 간다).
_AFTER_CONSONANT_ONLY = ("습니다", "습니까", "는다", "는다고", "는다면", "는다는")

# With 으 after a consonant. A first letter ㄴ, ㄹ, ㅁ or ㅂ is written under the syllable
# before it (가 + ㄹ게 = 갈게), and after a consonant it makes 은, 을, 음, 읍 (먹을게).
_EU_ENDINGS = (
    "면", "면서", "며", "니", "니까", "나", "러", "려", "려고", "려면", "려는", "려던",
    "ㄹ", "ㄹ게", "ㄹ께", "ㄹ래", "ㄹ까", "ㄹ걸", "ㄹ지", "ㄹ지도", "ㄹ지라도", "ㄹ수록", "ㄹ텐데", "ㄹ테니", "ㄹ테니까",
    "ㄹ테야", "ㄹ테지", "ㄹ거", "ㄹ건", "ㄹ것", "ㄹ거야", "ㄹ거예", "ㄹ거에", "ㄹ거라", "ㄹ거란", "ㄹ건데",
    "ㄹ때", "ㄹ듯", "ㄹ수", "ㄹ뿐", "ㄹ줄",
    "ㄴ", "ㄴ데", "ㄴ지", "ㄴ가", "ㄴ걸", "ㄴ게", "ㄴ거", "ㄴ건", "ㄴ것", "ㄴ거야", "ㄴ채", "ㄴ척", "ㄴ줄", "ㄴ적", "ㄴ후",
    "ㄴ다", "ㄴ다고", "ㄴ다면", "ㄴ다는", "ㄴ단", "ㄴ다며", "ㄴ대", "ㄴ듯", "ㄴ들",
    "ㅁ",
    "ㅂ시다", "ㅂ니다", "ㅂ니까",
    "십시오", "소서", "리", "리라", "렴", "라", "라고", "라는", "란", "므로",
)
_UNDER = "ㄴㄹㅁㅂ"
# On the 아/어 form: 해서, 해도, 해야, 해라.
_INFINITIVE_ENDINGS = ("", "서", "서는", "선", "서도", "서야", "도", "야", "야지", "야만", "라")

# A second verb written onto the first (안아줘: 안다 with 주다). The whole is looked for as
# a verb of its own (돌아오다) before the first verb alone.
_HELPERS = ("버리", "드리", "주", "보", "지", "가", "오", "있", "놓", "두", "내", "대")
# "하지마" and "울지않아" written as one word, and "보고싶어".
_AFTER_JI = ("마", "말", "않", "못")
_AFTER_GO = ("싶", "있")

# No verb ends like this before 다: what is left after a wrong cut ("먹느", from 먹는 read as
# 먹느 with ㄴ; "간다" kept whole). 모으다 is the one verb in 으.
_NEVER_LAST = frozenset("느드스즈츠브므흐다")
_NEVER_LAST_OF_SEVERAL = frozenset("게데께까요")


def _stems_of(form: str) -> list[_Stem]:
    """Every stem the form could stand on, for each ending it could have."""
    found: list[_Stem] = []

    for ending in _INFINITIVE_ENDINGS:
        if len(form) > len(ending) and form.endswith(ending):
            found += _infinitive(form[: len(form) - len(ending)])

    for ending in (*_PLAIN_ENDINGS, *_BEFORE_N, *_AFTER_CONSONANT_ONLY):
        if len(form) > len(ending) and form.endswith(ending):
            base = form[: -len(ending)]
            if ending in _AFTER_CONSONANT_ONLY and _cut(base[-1])[2] == "":
                continue
            found += _plain(base, before_n=ending in _BEFORE_N)

    for ending in _EU_ENDINGS:
        under, rest = (ending[0], ending[1:]) if ending[0] in _UNDER else ("", ending)
        if not form.endswith(rest) or len(form) <= len(rest):
            continue
        base = form[: len(form) - len(rest)]
        if under:
            lead, vowel, tail = _cut(base[-1])
            if tail == under:
                found += _eu_stems(base[:-1] + _put(lead, vowel), drops_l=True)  # 갈게: 가; 먹을게: 먹으
        else:
            first = _cut(rest[0])[0]
            found += _eu_stems(base, drops_l=first in "ㄴㅅ", keeps_l=first in "ㄹㅁ")

    # "가지마", "울지않아", "보고싶어": the stem stands before 지 or 고.
    for at in range(max(1, len(form) - 5), len(form) - 1):
        if (form[at] == "지" and form[at + 1] in _AFTER_JI) or (form[at] == "고" and form[at + 1] in _AFTER_GO):
            found += _plain(form[:at])
    return found


def _main_verbs(stem: str) -> list[_Stem]:
    """The first verb of two written as one: 안아주 is 안다, 해보 is 하다."""
    for helper in _HELPERS:
        if stem.endswith(helper) and len(stem) > len(helper):
            return [
                found
                for inner, weak in _infinitive(stem[: -len(helper)])
                for found in _unwrap(inner, weak)
            ]
    return []


# Rare verbs that a pronoun with an ending is written like. 너니까 is "because it is you",
# never 널다 (to hang out the washing); 우리니까 is not 우리다 (to steep).
_WRITTEN_LIKE_A_PRONOUN = {
    "너": ("널다", "너르다"),
    "저": ("절다",),
    "그": ("그르다",),
    "우리": ("우리다",),
    "여기": ("여기다",),
}


def _possible(stem: str) -> bool:
    last = stem[-1]
    if last == "으":
        return stem.endswith("모으")
    return last not in _NEVER_LAST and not (len(stem) > 1 and last in _NEVER_LAST_OF_SEVERAL)


def verb_readings(word: str) -> list[VerbReading]:
    """The verbs and adjectives a word as sung could be a form of.

    The one that covers most of the word comes first: 돌아서 is 돌아서다 before it is 돌다
    with 아서."""
    word = word.strip()
    if not is_korean_word(word) or len(word) > MAX_WORD_LENGTH:
        return []
    # The polite 요 goes on after everything else: 해요, 했어요, 할게요.
    polite = word.endswith("요") and len(word) > 1
    form = word[:-1] if polite else word

    stems = _stems_of(form)
    if polite and form.endswith("세") and len(form) > 1:
        # 하세요, 읽으세요: the honorific, which takes 으 after a consonant. 계세요 is 계시다.
        stems += _eu_stems(form[:-1], drops_l=True)
        if (form[:-1] + "시").endswith(_HONORIFIC_VERBS):
            stems.append((form[:-1] + "시", False))

    readings: list[VerbReading] = []
    for raw, weak in stems:
        for stem, stem_weak in _unwrap(raw, weak):
            if not _possible(stem):
                continue
            readings.append(VerbReading(stem + "다", len(word) - len(stem), stem_weak))
            # The first verb of two: one more than its syllables say, as the second verb is
            # a word and no ending. 해가 is 해 (the sun) with 가 before it is 하다 with 가다.
            readings.extend(
                VerbReading(main + "다", len(word) - len(main) + 1, main_weak or stem_weak)
                for main, main_weak in _main_verbs(stem)
                if _possible(main)
            )

    unlikely = next((verbs for pronoun, verbs in _WRITTEN_LIKE_A_PRONOUN.items() if word.startswith(pronoun)), ())
    best: dict[str, VerbReading] = {}
    for reading in sorted(readings, key=lambda each: each.size):  # stable: equal sizes keep their order
        if reading.lemma != word and reading.lemma not in unlikely:
            best.setdefault(reading.lemma, reading)
    return list(best.values())[:MAX_READINGS]


# --- which reading to believe -------------------------------------------------------------------

# With a particle these are that word and nothing else: 나를 is "me" and not 나르다 (to carry)
# with ㄹ, 다신 is "again" and not 달다 under an honorific, 노래도 is "the song too" and not
# 노랗다 (yellow) with 도.
_NEVER_VERBS = frozenset({"나", "너", "저", "그", "우리", "여기", "다시", "노래"})
# Nouns sung with a particle more often than the verb written the same way is sung with an
# ending: 비는 is the rain before it is 빌다 (to pray), 숨을 a breath before 숨다 (to hide).
# 엄만 is 엄마 (mum) with ㄴ, and not the syllable 엄 with 만.
_SUNG_AS_NOUNS = frozenset(
    {"이", "비", "새", "배", "때", "개", "물", "삶", "집", "숨", "속", "신", "입", "답", "다리", "엄마"}
)
# Nouns of one syllable that are sung with a particle too, where the verb is sung more:
# 안은 is 안다 (to hold) before it is 안 (the inside), 낮은 is 낮다 (low) before 낮 (the day),
# 거는 is 걸다 (to hang) before it is 거 (the thing).
_SHORT_NOUNS = frozenset({"안", "차", "품", "낮", "피", "남", "거"})
# Of two verbs with forms written alike, the one sung far more: 갈게 is 가다 (to go) before
# 갈다 (to grind), 사니 is 살다 (to live) before 사다 (to buy).
_SUNG_VERBS = frozenset({"가다", "주다", "쓰다", "자다", "지다", "서다", "살다", "길다", "풀다"})


def likely_first(nouns: list[NounReading], verbs: list[VerbReading]) -> list[Reading]:
    """The readings to believe, likeliest first, of those the dictionary has a word for.

    The reading that covers more of the word comes first: 고기를 is 고기 with 를 before it is
    고다 with 기를, and 사랑하고 is 사랑하다 with 고 before it is 사랑 with 하고. Where a noun
    and a verb cover as much (가지는: 가지 with 는, or 가지다 with 는), the verb comes first,
    as most sung words that end like this are verbs, unless the noun is one sung with a
    particle all the time.

    Some readings are too weak to stand beside another that covers as much: a noun of one
    syllable, as the dictionary has a page for nearly every syllable (우는 is 울다, and not
    우 with 는), a particle shortened onto the word (배운 is 배우다, and not 배우 with ㄴ), and
    a guess to fall back on, which stands only alone.
    """
    made_of = {verb.lemma for verb in verbs}
    sure = [
        noun
        for noun in nouns
        # 노래하고 is 노래하다 (to sing) with 고, where the dictionary has that verb.
        if noun.stem in _NEVER_VERBS and not (noun.particle == "하고" and noun.stem + "하다" in made_of)
    ]
    if sure:
        return sure[:1]
    verbs = [verb for verb in verbs if not verb.weak] or verbs

    def stands(noun: NounReading) -> bool:
        if noun.stem in _SUNG_AS_NOUNS:
            return True
        shortened = noun.particle in SHORTENED
        short = len(noun.stem) == 1 and noun.stem not in _SHORT_NOUNS
        if any(verb.size <= noun.size and not verb.weak for verb in verbs) and (shortened or short):
            return False
        return not (shortened and any(other.size <= noun.size and other.particle not in SHORTENED for other in nouns))

    nouns = [noun for noun in nouns if stands(noun)]
    if nouns:
        verbs = [verb for verb in verbs if not verb.weak]

    def order(reading: Reading) -> tuple[int, int]:
        if isinstance(reading, NounReading):
            if reading.stem in _SUNG_AS_NOUNS:
                # 다린 is 다리 (a leg, a bridge) with ㄴ before it is 다리다 (to iron) with ㄴ.
                return reading.size - (reading.particle in SHORTENED), 0
            return reading.size, 3
        return reading.size, 1 if reading.lemma in _SUNG_VERBS else 2

    return sorted([*verbs, *nouns], key=order)  # stable: readings of a kind keep their order
