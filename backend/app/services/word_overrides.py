"""Meanings checked by hand for very common words.

A dictionary lists a word's meanings in the order its editors wrote them, which is often the
order of the word's history and not of its use: Norwegian "å" is first "a stream" and only
then the "to" before every verb, "får" is a sheep before it is a form of "få" (to get). These
are the words a learner taps most, so the meaning that is nearly always sung is written down
here and comes first. The dictionary's own entry stays beside it, and the line a word is sung
in can still choose it ("a sheep in the field").

Every entry is here because the sweep of the most common words (scripts/dictionary_sweep.py)
showed the dictionary leading with something else. A report from the "This is wrong" button
is fixed the same way: add the word here.

The value is the meaning, or (meaning, dictionary form) for a word that is a form of another:
"går" is sung far more often as a form of "gå" than as the "går" of "i går" (yesterday).
Senses are separated with "; " and the first one is what a card shows.
"""

Fixed = str | tuple[str, str]

FIXED_MEANINGS: dict[str, dict[str, Fixed]] = {
    "no": {
        "å": "to (before a verb)",
        "en": "a, an; one",
        "av": "of; by; from",
        "for": "for; because; too",
        "de": "they; the (plural)",
        "det": "it; that; the",
        "den": "it; that; the",
        "om": "about; if; in (time)",
        "som": "who, which, that; as, like",
        "kan": ("can, to be able to", "kunne"),
        "kunne": "can, to be able to; could",
        "bli": "to become; to be (passive); to stay",
        "blir": ("to become; to be (passive)", "bli"),
        "ble": ("to become; to be (passive)", "bli"),
        "blitt": ("to become; to be (passive)", "bli"),
        "bare": "only, just",
        "få": "to get, receive; few",
        "får": ("to get, receive", "få"),
        "går": ("to go, walk", "gå"),
        "helt": "completely, totally; hero",
        "tro": "to believe, think; faith; faithful",
        "tror": ("to believe, think", "tro"),
        "ville": "to want to; would",
        "sett": ("to see", "se"),
        "trenge": "to need",
        "trenger": ("to need", "trenge"),
        "gir": ("to give", "gi"),
        "vår": "our; spring",
        "finne": "to find",
        "finner": ("to find", "finne"),
        "komme": "to come",
        "stå": "to stand",
        "står": ("to stand", "stå"),
        "gode": ("good", "god"),
        "skje": "to happen; spoon",
        "skjer": ("to happen", "skje"),
        "bruker": ("to use", "bruke"),
        "mine": ("my, mine", "min"),
        "grunn": "reason, cause; ground; shallow",
        "mann": "man; husband",
        "ganger": ("time, occasion", "gang"),
        "hatt": ("to have", "ha"),
        "vise": "to show; song",
        "viser": ("to show", "vise"),
        "satt": ("to sit", "sitte"),
        "ganske": "quite, rather",
        "videre": "further, onward",
        "svært": "very",
        "hjelp": "help",
        "klare": "to manage, be able to",
        "klarer": ("to manage, be able to", "klare"),
    },
    # Japanese words are looked up by their dictionary form, so that is what is listed. Each
    # of these is written in kana in a song, and the dictionary answers with a word that is
    # written in kanji: くれる as 暮れる (to get dark), せい as 姓 (surname).
    "ja": {
        "くれる": "to give (to me); to do (for me)",
        "やめる": "to stop, to quit",
        "おる": "to be, to exist",
        "ば": "if, when",
        "ねえ": "hey; right?, isn't it?",
        "せい": "fault, cause; because of",
    },
    "zh": {
        # The dictionary opens with a long note on 老 before surnames ("老王").
        "老": "old; experienced; always",
    },
}


def fixed_meaning(word: str, language: str) -> tuple[str, str | None] | None:
    """(meaning, dictionary form or None) checked by hand for this word, if it has one."""
    fixed = FIXED_MEANINGS.get(language, {}).get(word.strip().lower())
    if fixed is None:
        return None
    return (fixed, None) if isinstance(fixed, str) else fixed
