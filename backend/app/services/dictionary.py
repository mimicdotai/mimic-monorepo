"""Word look-ups from free dictionaries, used to fill flashcards without an AI model.

Japanese uses Jisho (it also resolves conjugated forms to the dictionary form); the other
languages use English Wiktionary. Both are best-effort: any failure returns None and the card is
left for the user to complete.
"""

import html
import logging
import re
import unicodedata
from dataclasses import dataclass, replace
from typing import NamedTuple
from urllib.parse import quote, unquote

import httpx
from starlette.concurrency import run_in_threadpool

from app.config import get_settings
from app.services import japanese_dictionary, wiktionary_store
from app.services.korean import (
    KOREAN_PARTICLES,
    NounReading,
    VerbReading,
    is_korean_word,
    likely_first,
    noun_readings,
    verb_readings,
)
from app.services.word_overrides import fixed_meaning, in_small_letters, with_a_capital

logger = logging.getLogger(__name__)

JISHO_SEARCH_URL = "https://jisho.org/api/v1/search/words"
WIKTIONARY_DEFINITION_URL = "https://en.wiktionary.org/api/rest_v1/page/definition/{word}"
WIKTIONARY_API_URL = "https://en.wiktionary.org/w/api.php"
# Wiktionary files Norwegian under Bokmål, plain Norwegian and Nynorsk.
WIKTIONARY_LANGUAGE_KEYS = {
    "fr": ("fr",),
    "it": ("it",),
    "no": ("nb", "no", "nn"),
    "ne": ("ne",),
    "ja": ("ja",),
    "es": ("es",),
    "pt": ("pt",),
    "de": ("de",),
    "ru": ("ru",),
    "uk": ("uk",),
    "ko": ("ko",),
    "nl": ("nl",),
    "pl": ("pl",),
    "tr": ("tr",),
    "vi": ("vi",),
    "sv": ("sv",),
    "da": ("da",),
    "id": ("id",),
    "fi": ("fi",),
    "zh": ("zh",),
}
# The names Wiktionary files each language under. Its answer keys most languages by their
# code but puts some under "other" (both written forms of Norwegian), so entries are found by
# name first.
WIKTIONARY_LANGUAGE_NAMES = {
    "fr": ("French",),
    "it": ("Italian",),
    "no": ("Norwegian Bokmål", "Norwegian", "Norwegian Nynorsk"),
    "ne": ("Nepali",),
    "ja": ("Japanese",),
    "es": ("Spanish",),
    "pt": ("Portuguese",),
    "de": ("German",),
    "ru": ("Russian",),
    "uk": ("Ukrainian",),
    "ko": ("Korean",),
    "nl": ("Dutch",),
    "pl": ("Polish",),
    "tr": ("Turkish",),
    "vi": ("Vietnamese",),
    "sv": ("Swedish",),
    "da": ("Danish",),
    "id": ("Indonesian",),
    "fi": ("Finnish",),
    "zh": ("Chinese",),
}


def korean_stems(word: str) -> list[str]:
    """The word with one trailing particle removed, for each particle it could end in."""
    return [word[: -len(ending)] for ending in KOREAN_PARTICLES if word.endswith(ending) and len(word) > len(ending)]


REQUEST_TIMEOUT_SECONDS = 8.0
MAX_MEANINGS = 3
CHECKED_BY_HAND = "Mimic"  # the source of a meaning from word_overrides.py
MAX_GLOSSES = 30
MAX_CACHE_ENTRIES = 5000

_TAG = re.compile(r"<[^>]+>")
_SPACES = re.compile(r"\s+")
_UNSPOKEN = re.compile(r"<(style|sup|script)\b[^>]*>.*?</\1>", re.DOTALL | re.IGNORECASE)
_BREAK = re.compile(r"<br\b[^>]*>|</(?:p|div|li|dd|dt|td|th|tr)>", re.IGNORECASE)
# Marks that take no room on the page: direction marks and joiners.
_INVISIBLE = {code: None for code in (0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x2060, 0xFEFF)}
_EDGE_PUNCTUATION = " \t\n.,;:!?¡¿\"'“”‘’«»()[]{}…—–-、。！？「」『』・"


@dataclass(frozen=True)
class WordEntry:
    meaning: str
    reading: str | None = None
    dictionary_form: str | None = None
    source: str = ""
    # Every meaning found, for matching against a translation (``meaning`` is the short form).
    glosses: tuple[str, ...] = ()
    # Other words written or read exactly the same (そば is buckwheat 蕎麦, and "beside" 側).
    # The line a word is sung in says which one it is.
    alternatives: tuple["WordEntry", ...] = ()
    # The kinds of word the dictionary says it is, named as the lyrics name them ("noun",
    # "particle", ...). に sung as a particle is not 二, "two".
    kinds: tuple[str, ...] = ()
    # Japanese: the word is normally written in kana, whatever kanji the dictionary lists.
    kana_word: bool = False
    # What the dictionary says of a word that is only a form of another ("third-person
    # singular present of sein"). Set when the meaning given here is that other word's.
    form_of: str | None = None
    # The words a page says this one is a form of ("die": a form of "der"), for looking
    # those up; whether it names them before any meaning of its own; and whether naming them
    # is all the page does.
    points_to: tuple[str, ...] = ()
    points_as: tuple[str, ...] = ()  # what the page calls it, for each: "present of få"
    # The parts of speech it is one under, for each: "Verb", or "Determiner|Pronoun".
    points_part: tuple[str, ...] = ()
    points_first: bool = False
    only_points: bool = False

    @property
    def first_sense(self) -> str:
        """Only the first, most common sense: short enough to learn from a card."""
        return first_sense(self.meaning)


_REMARK = re.compile(r"\s*\(([^()]*)\)")
_SPACE_BEFORE_COMMA = re.compile(r"\s+([,;])")
_PLACEHOLDER = re.compile(r"\[((?:some|any)(?:thing|one|body|where)|sth|sb|verb|noun|adjective|number)\]", re.IGNORECASE)
_ALL_SENSES = re.compile(r"\s*\((?:in )?all (?:senses|meanings)\)", re.IGNORECASE)
_NESTED_REMARK = re.compile(r"\(([^()]*)\(([^()]*)\)([^()]*)\)")
_LATIN_NAME = re.compile(r"[A-Z][a-z]+ [a-z]+(?: (?:var\. |subsp\. )?[a-z]+)?")


def without_usage_remarks(sense: str) -> str:
    """A sense without its long bracketed usage remark: "to be (followed by substantives only)"
    -> "to be". Short brackets that tell senses apart ("bank (of a river)") stay."""
    def dropped(found: re.Match) -> str:
        remark = found.group(1)
        # Long remarks go, and so does a plant's or animal's Latin name ("Fagopyrum esculentum").
        return "" if len(remark.split()) > 3 or _LATIN_NAME.fullmatch(remark) else found.group(0)

    # A remark with brackets of its own is one remark: "first (ordinal form of um (“one”))".
    while (flat := _NESTED_REMARK.sub(r"(\1\2\3)", sense)) != sense:
        sense = flat
    trimmed = _REMARK.sub(dropped, sense)
    # Jisho writes a gap to fill as "...": "appearing ..., looking ..." reads better without.
    # A gap between two words is part of the meaning: "the ... the", "from … onward".
    trimmed = re.sub(r"\s*(?:\.\.\.|…)(?=\s*(?:[,;)]|$))", "", trimmed)
    trimmed = re.sub(r"(^|[,;(]\s*)(?:\.\.\.|…)\s*", r"\1", trimmed)
    trimmed = " ".join(trimmed.split()).strip(" ,;")
    return trimmed or sense


# A card's meaning is read at a glance; longer than this and it is a paragraph.
LONGEST_SENSE = 70
_EXPLAINS_THE_REST = re.compile(
    r"(?:especially|usually|often|chiefly|particularly|typically|generally|mainly|mostly|used|that is|i\.e\.|e\.g\.|"
    r"an?|the|which|who|whose|as opposed|in contrast|contrast(?:s|ed|ing)?|such as|like|including|but)\b",
    re.IGNORECASE,
)


def fitting(sense: str) -> str:
    """A sense cut to what a card can show, where it runs on: "water, a liquid that is
    transparent, colorless, odorless, and tasteless in its pure form" -> "water, a liquid
    that is transparent, colorless, odorless". Cut between its parts, never inside one."""
    if len(sense) <= LONGEST_SENSE:
        return sense
    kept: list[str] = []
    for part in sense.split(", "):
        # What explains the parts before it goes too: "to be, especially a quality that ...".
        if len(", ".join([*kept, part])) > LONGEST_SENSE or (kept and _EXPLAINS_THE_REST.match(part)):
            break
        kept.append(part)
    return ", ".join(kept) if kept else sense


def all_senses(meaning: str) -> str:
    """Every sense of an entry, each tidied the way a card's first sense is."""
    return "; ".join(without_usage_remarks(sense) for sense in meaning.split("; ") if sense.strip())


_IN_BRACKETS = re.compile(r"\s*\([^()]*\)")
MAX_PAGE_SENSES = 8


def _pieces(sense: str) -> list[str]:
    """A sense at its commas, leaving those inside brackets: "bare, naked (of a person, a
    tree)" is "bare" and "naked (of a person, a tree)"."""
    pieces, depth, start = [], 0, 0
    for index, char in enumerate(sense):
        if char in "([":
            depth += 1
        elif char in ")]":
            depth = max(0, depth - 1)
        elif char == "," and depth == 0 and sense[index + 1 : index + 2] == " ":
            pieces.append(sense[start:index])
            start = index + 2
    pieces.append(sense[start:])
    return [piece.strip() for piece in pieces if piece.strip()]


def distinct_senses(meanings: list[str]) -> str:
    """Every sense of a word and of the words written the same, each thing said once.

    The meaning shown first is often said again by the dictionary's own entry: "when" and
    then "when (at what time)", "only, just" and then "only, merely, just". What was said
    is left out of what follows ("merely"), and a sense with nothing new is dropped."""
    said: set[str] = set()
    kept: list[str] = []
    for meaning in meanings:
        for sense in meaning.split("; "):
            fresh = []
            for piece in _pieces(without_usage_remarks(sense)):
                # "to go, walk" has said "to walk, go".
                key = _IN_BRACKETS.sub("", piece).strip().lower().removeprefix("to ")
                if key and key not in said:
                    said.add(key)
                    fresh.append(piece)
            if fresh:
                kept.append(", ".join(fresh))
    return "; ".join(kept[:MAX_PAGE_SENSES])


def same_word_meanings(entry: WordEntry, word: str, language: str) -> list[str]:
    """The meanings of the entry's own word, without those of other words written the same.

    "når" is "when", and also a form of "nå" (to reach), which is another word and left
    out. The dictionary's own entry for the word, kept beside a meaning checked by hand,
    is the same word and stays. A Japanese or Chinese dictionary lists each word written
    this way as an entry of its own, so only the first is the word."""
    if language in ("ja", "zh"):
        return [entry.meaning]

    def base(each: WordEntry) -> str:
        # A word that is its own dictionary form may say so or leave it unsaid.
        return (each.dictionary_form or word).lower()

    return [each.meaning for each in (entry, *entry.alternatives) if each is entry or base(each) == base(entry)]


def first_sense(meaning: str) -> str:
    """Senses are joined with "; " - keep the first ("to go, to move; to proceed" -> "to go, to move")."""
    first = meaning.split("; ", 1)[0].strip() or meaning.strip()
    return fitting(without_usage_remarks(first))


_cache: dict[tuple[str, str], WordEntry | None] = {}


def _headers() -> dict[str, str]:
    return {"User-Agent": get_settings().lrclib_user_agent}


def _plain(text: str) -> str:
    # A style sheet or a footnote mark inside the text is not part of what it says, and a
    # line break stands between two words.
    text = _BREAK.sub(" ", _UNSPOKEN.sub("", text))
    return _SPACES.sub(" ", html.unescape(_TAG.sub("", text)).translate(_INVISIBLE)).strip()


MAX_ALTERNATIVES = 6
_KANA_ALONE = "Usually written using kana alone"


def _jisho_kind(part: str) -> str | None:
    """Jisho's name for a part of speech as the kind of word the lyrics show for it."""
    name = part.strip().lower()
    if name.startswith(("auxiliary", "particle", "copula")):
        return "particle"  # the lyrics call verb endings (た, ます, たい) particles too
    if name.startswith("pronoun"):
        return "pronoun"
    if name.startswith(("noun or verb acting prenominally", "pre-noun adjectival")) or "adjective" in name:
        return "adjective"
    if name.startswith(("noun", "numeric", "counter", "adverbial noun", "temporal noun", "proper noun")):
        return "noun"
    if name.startswith("adverb"):
        return "adverb"
    if name.startswith("conjunction"):
        return "conjunction"
    if name.startswith("interjection"):
        return "interjection"
    if name.startswith(("prefix", "suffix")):
        return "other"
    if "verb" in name:
        return "verb"
    return None


def _jisho_entry(entry: object) -> WordEntry | None:
    if not isinstance(entry, dict):
        return None
    forms = entry.get("japanese") or [{}]
    form = forms[0] if isinstance(forms[0], dict) else {}
    meanings: list[str] = []
    glosses: list[str] = []
    kinds: list[str] = []
    kana_word = not form.get("word")
    first = True
    senses = [sense for sense in entry.get("senses") or [] if isinstance(sense, dict)]
    # An encyclopedia's line about the thing ("Paddy field" after "rice field") is not a
    # meaning of the word; it is only used where the dictionary has nothing else.
    own = [sense for sense in senses if "Wikipedia definition" not in (sense.get("parts_of_speech") or [])]
    for sense in own or senses:
        definitions = sense.get("english_definitions")
        if not definitions:
            continue
        parts = [str(part) for part in sense.get("parts_of_speech") or []]
        # Jisho names no part of speech for an exclamation (これ, "hey!").
        found = [_jisho_kind(part) for part in parts] if parts or not first else ["interjection"]
        kinds.extend(kind for kind in found if kind and kind not in kinds)
        if first and _KANA_ALONE in (sense.get("tags") or []):
            kana_word = True
        first = False
        glosses.extend(str(item) for item in definitions)
        if len(meanings) < MAX_MEANINGS:
            meanings.append(", ".join(str(item) for item in definitions[:3]))
    if not meanings:
        return None
    return WordEntry(
        glosses=tuple(glosses[:MAX_GLOSSES]),
        meaning="; ".join(meanings),
        reading=form.get("reading") or None,
        dictionary_form=form.get("word") or form.get("reading") or None,
        source="Jisho",
        kinds=tuple(kinds),
        kana_word=kana_word,
    )


_JAPANESE_SCRIPT = re.compile("[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff66-\uff9f々〆]")


def _is_written_as(entry: object, word: str) -> bool:
    """Whether the entry is this very word: one of its spellings or readings is the word."""
    if not isinstance(entry, dict):
        return False

    def same(form: object) -> bool:
        # Full-width letters are the same letters: "ＯＫ" is "OK".
        return isinstance(form, str) and unicodedata.normalize("NFKC", form).casefold() == wanted

    wanted = unicodedata.normalize("NFKC", word).casefold()
    return any(
        isinstance(form, dict) and (same(form.get("word")) or same(form.get("reading")))
        for form in entry.get("japanese") or []
    )


def parse_jisho(payload: object, word: str | None = None) -> WordEntry | None:
    """The first entry found. With ``word``, the other entries written or read exactly like it
    are kept as alternatives."""
    entries = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(entries, list) or not entries:
        return None
    if word and not _JAPANESE_SCRIPT.search(word):
        # A word in Latin letters ("baby", "the", "a") is searched as English, and answered
        # with Japanese words that mean it: "a" came back as 亜, "sub-, second-rate". Only an
        # entry that is written like it is the word ("ＯＫ").
        entries = [entry for entry in entries if _is_written_as(entry, word)]
        if not entries:
            return None
    main = _jisho_entry(entries[0])
    if main is None or not word:
        return main
    others = [
        other
        for entry in entries[1:]
        if _is_written_as(entry, word) and (other := _jisho_entry(entry)) is not None
    ]
    return replace(main, alternatives=tuple(others[:MAX_ALTERNATIVES])) if others else main


def written_dictionary_form(entry: WordEntry | None) -> str | None:
    """An entry's dictionary form as the word is written.

    Jisho files a word under a kanji spelling even where it is "usually written using kana
    alone": とても under 迚も, やっぱり under 矢っ張り, アメリカ under 亜米利加. Such a word's
    dictionary form is its reading: a card for とても has no other form to name, and one for
    やって names やる, not 遣る."""
    if entry is None:
        return None
    if entry.kana_word and entry.reading:
        return entry.reading
    return entry.dictionary_form


def entry_for_kind(entry: WordEntry | None, kind: str | None) -> WordEntry | None:
    """The word that was sung, going by the kind of word it is in its line.

    Jisho answers に with 二 ("two") and て with 手 ("hand"): sung as particles, they are the
    particles, which the dictionary lists further down. The first entry stays unless it cannot
    be this kind of word and another one written the same can. After that only words of the
    same kind are left to choose between by the line's meaning.
    """
    if entry is None or not kind or not entry.kinds:
        return entry
    same_kind = tuple(other for other in entry.alternatives if kind in other.kinds)
    if kind in entry.kinds:
        return replace(entry, alternatives=same_kind) if entry.alternatives else entry
    if not same_kind:
        return entry
    return replace(same_kind[0], alternatives=same_kind[1:])


def entry_for_line(entry: WordEntry | None, said: str | None, translation: str | None) -> WordEntry | None:
    """The word that was sung, where the dictionary has several written the same.

    The first entry stays unless the translated line agrees with another one and not with it:
    first going by the word's own place in the translation, then by the whole line.
    """
    from app.services.word_match import find_translation_matches

    if entry is None or not entry.alternatives:
        return entry
    for evidence in (said, translation):
        if not evidence:
            continue
        if find_translation_matches(evidence, [entry.meaning, *entry.glosses]):
            return entry
        for other in entry.alternatives:
            if find_translation_matches(evidence, [other.meaning, *other.glosses]):
                return other
    return entry


# --- Wiktionary --------------------------------------------------------------------------------
#
# A page lists a word's definitions in the order its editors wrote them, which is not the
# order a learner needs. The letter of the alphabet comes before the word ("de" is first the
# name of the letter D), and a form of another word says only that ("plural of le"). Each
# definition is read for what it is, and the ones with a meaning are put first.

# Words that describe a form, not a meaning: with "of <word>" after them they make a pointer
# ("genitive singular of дом"). "piece of cake" has none of them and is a meaning.
GRAMMAR_WORDS = (
    "abbreviation|ablative|accusative|acronym|active|adessive|adverbial|allative|alternative|apocopic|"
    "attributive|augmentative|case|clipping|clitic|combining|comparative|conditional|conjugation|"
    "construct|contraction|dated|dative|declension|definite|diminutive|elative|ellipsis|essive|feminine|"
    "form|forms|future|genitive|gerund|illative|imperative|imperfect|imperfective|indefinite|indicative|"
    "inessive|infinitive|inflection|initialism|instrumental|locative|masculine|misspelling|mutation|"
    "neuter|nominative|nonstandard|oblique|participle|partitive|passive|past|perfective|person|plural|"
    "possessive|prepositional|present|preterite|reading|romanization|romanisation|singular|spelling|"
    "subjunctive|superlative|supine|synonym|tense|translative|variant|vocative"
)
FORM_POINTER = re.compile(
    rf"\b(?:{GRAMMAR_WORDS})\b[^;,]*\bof:?\s+\S+(?:\s\S+)?(?:\s*\([^()]*\))?\s*[.:]?\s*$",
    re.IGNORECASE,
)
INFLECTION_LIST = re.compile(r"^\s*inflection of\b", re.IGNORECASE)
LETTER_SENSE = re.compile(
    r"\bletter of the\b[^;]*\balphabet\b|\bname of the\b[^;]*\bletter\b|\bletter\b[^;]*\bscript\b|"
    r"\ba letter used in\b|\b(?:represented|denoted) by th(?:is|e) letter\b|\bsyllabic block\b|"
    r"\b(?:hiragana|katakana|hangul|kana) (?:syllable|letter|character)\b|"
    r"^(?:the )?(?:name of )?(?:the )?letter \S{1,3}\.?$",
    re.IGNORECASE,
)
EDITOR_NOTE = re.compile(
    r"rfdef|needs a (?:translation|definition)|please (?:help|add)|this term needs|"
    r"definition (?:is )?(?:missing|needed)|request for|removed with the spelling reform",
    re.IGNORECASE,
)
# Parts of a page that are about the writing, not about a word.
_WRITING_PARTS = frozenset({"letter", "symbol", "syllable", "character", "diacritical mark", "punctuation mark"})
_POINTER_START = re.compile(rf"^(?:[\w/’'-]+\s+){{0,8}}?(?:{GRAMMAR_WORDS})\b[^;:]*\bof\b", re.IGNORECASE)
_NESTED_LIST = re.compile(r"<(ol|ul|dl)\b[^>]*>(?:(?!<\1\b).)*?</\1>", re.DOTALL | re.IGNORECASE)
_OPENED_BRACKET = re.compile(r"\s*[(\[]$")
# ": see -는 (-neun)" after a form's description, or "see kaum non" as a whole definition,
# sends the reader to another page. It is not a meaning of the word.
_SEE_START = re.compile(
    r"^(?:\s|[:;,.]|&#58;|&nbsp;|</?span\b[^>]*>)*(?:<i>\s*)?see(?:\s+also)?(?:\s+the\s+entry\s+(?:at|for))?\b",
    re.IGNORECASE,
)
_WORD_OF_THE_LANGUAGE = re.compile(r'<(i|span|b|strong)\b[^>]*\blang="[^"]*"[^>]*>.*?</\1>', re.DOTALL | re.IGNORECASE)
_MENTION_SPAN = re.compile(r'<span\b[^>]*\bclass="[^"]*\b(?:form-of-definition|use-with-mention)\b[^"]*"[^>]*>', re.IGNORECASE)
_GLOSS_SPAN = re.compile(r'<span\b[^>]*\bclass="[^"]*\bmention-gloss\b(?!-)[^"]*"[^>]*>', re.IGNORECASE)
_SPAN_TAG = re.compile(r"<(/?)span\b[^>]*>", re.IGNORECASE)
# A word of the language itself inside a definition: the word a form points at.
_MENTIONED_WORD = re.compile(
    r'<(?:i|span|b|strong)\b[^>]*\blang="[^"]*"[^>]*>\s*<a\b(?P<link>[^>]*)>(?P<text>.*?)</a>',
    re.DOTALL | re.IGNORECASE,
)
_LINKED_PAGE = re.compile(r'\bhref="(?:https?://en\.wiktionary\.org)?/wiki/([^"#?]+)', re.IGNORECASE)
# The stress mark a dictionary puts over a word and nobody writes: "го́род" is "город".
_STRESS_MARK = re.compile("(?<=[\u0400-\u04ff])[\u0300\u0301]")
# "[with dative] in, inside", "to go [with à ‘to a location’]", "month [from c. 1100]": a note
# on grammar or on the word's age is not part of the meaning. "from […] onward" is.
_SQUARE_NOTE = re.compile(
    r"^\s*\[[^\[\]]*\]\s*|\s*\[[^\[\]]*\]\s*$|"
    r"\s*\[\s*(?:with\b|\+|from\b|c\.|circa\b|since\b|until\b|early\b|mid\b|late\b|\d)[^\[\]]*\]",
    re.IGNORECASE,
)
_GAP = re.compile(r"\[\s*(?:…|\.\.\.)\s*\]")
# "(Can we verify this sense?)": a question from the dictionary's editors to each other.
_MAINTENANCE_SPAN = re.compile(r'<span\b[^>]*\bclass="[^"]*\bmaintenance-line\b[^"]*"[^>]*>', re.IGNORECASE)
_EDITORS_QUESTION = re.compile(r"\(\s*Can we [^()]*\?\s*\)", re.IGNORECASE)
_LEADING_BRACKETS = re.compile(r"^\s*(?:\([^()]*\)\s*)+")
# What opens an explanation and not a translation: "feminine of beau, used before a vowel".
_EXPLAINING = re.compile(
    r"^(?:used|use|see|especially|chiefly|now|also|as|when|only|but|and|or|which|that|with|in|after|before|if|"
    r"often|usually|generally|not|e\.g\.|i\.e\.|compare|from|for)\b",
    re.IGNORECASE,
)
# What opens a description of a word after its translation: "and; joins words, phrases or
# clauses", "Norway; a country in Scandinavia". ("formerly; used to" is a translation.)
_DESCRIBES = re.compile(
    r"^(?:used (?:to|as|in|for|with|after|before|when|by)\s+\S+\s+\S|"
    r"(?:indicat|express|denot|introduc|emphasi[sz])(?:es|ing)\s|joins?\s+\S+\s+\S|"
    r"(?:referring|refers) to\s|addressing\s|belonging to\b|designating\s|"
    r"the (?:first|second|third)[- ]person\s|the (?:cardinal|ordinal) number\s|"
    r"an? (?:country|city|town|river|state|region|province|municipality|county) (?:in|of|on)\s|"
    r"(?:someone|something|one|a person) (?:who|that|which)\s|the (?:act|state|quality|process) of\s|"
    r"(?:in|for|at|to|of|by) (?:what|which)\s|that which\s|pointing\s|joining\s|singles? out\s|forms? an?\s|"
    r"referring back to\s|familiar address\s|any (?:person|thing|one)\s|"
    r"(?:sometimes|especially|usually|often|typically|said of|preceding|implying|drawing attention|characteristic of)\s|"
    r"used \w+ly\b|in the construction\s|at or in\s|in an? \w+ (?:question|clause|sentence|construction|expression)\b|"
    r"(?:having|occurring|occupying|constituting)\s\S+\s\S|(?:greater|more|less|fewer) (?:in|than)\s|"
    r"the (?:object|subject|possessive|neuter|feminine|masculine|plural|singular|definite|indefinite|reflexive|polite) )",
    re.IGNORECASE,
)


def _describes(part: str) -> bool:
    """Whether a later part of a definition says something about the word, where the part
    before it translated it: "a furrow; a groove made by a plough". A translation is a few
    words, or a list of them; a phrase of six words and more is a definition in English."""
    if _DESCRIBES.search(part):
        return True
    while (bare := _REMARK.sub("", part)) != part:
        part = bare
    return any(len(words.split()) >= 6 for words in part.split(", "))


MAX_BASES = 2
# "To have", "A year": a meaning is not a sentence, and its first word takes no capital.
_SENTENCE_START = re.compile(
    r"^(?:To|A|An|The|For|Of|In|On|At|With|By|From|Not|Very|Some|Any|Something|Someone)\s(?=[a-z(])"
)
# A description written by hand in italics, where the dictionary's own mark is a span:
# "<i>first-person plural pronoun</i>; us".
_ITALIC_START = re.compile(
    r'^(?P<labels>\s*(?:<span\b[^>]*\busage-label-sense\b[^>]*>\s*</span>\s*)*)<i>(?!\s*\()(?P<inside>(?:(?!</?i\b).)*)</i>',
    re.DOTALL | re.IGNORECASE,
)
# "comparative form of <i>mycket</i>; more": the other word is marked as a word.
_MARKED_AFTER_OF = re.compile(r"\bof:?\s*<(?:i|b|strong)\b", re.IGNORECASE)


def _italics_as_description(markup: str) -> str:
    """The definition with a leading description in italics marked as the dictionary marks
    one, where a meaning follows it or it is all there is."""
    found = _ITALIC_START.match(markup)
    if found is None:
        return markup
    inside, rest = found.group("inside"), markup[found.end() :]
    if len(_plain(inside).split()) < 2:
        return markup  # "<i>see</i> -ci", "<i>Comparative</i> of lite"
    if _plain(inside).rstrip().endswith(":") or re.match(r"\s*[;:]", rest) or not _has_words(_plain(rest)):
        return f'{found.group("labels")}<span class="use-with-mention">{inside}</span>{rest}'
    return markup


def _mentioned_word(found: re.Match) -> str:
    """The word a mention names, as it is written: the page its link leads to.

    The text shown may carry marks that are no part of the spelling. Russian "города" is the
    "genitive singular of го́род", and the word to look up is "город"."""
    page = _LINKED_PAGE.search(found.group("link"))
    if page is not None:
        title = unquote(html.unescape(page.group(1))).replace("_", " ").strip()
        # A page grown too long is kept in parts: "a/languages A to L" is still the word "a".
        title = re.sub(r"/languages [A-Z] to [A-Z]$", "", title)
        if title and ":" not in title:  # not "Reconstruction:...", "Appendix:..."
            return title
    return _STRESS_MARK.sub("", _plain(found.group("text")))


_LEMMA_SPAN = re.compile(r'<span\b[^>]*\bclass="[^"]*\bform-of-definition-link\b[^"]*"[^>]*>', re.IGNORECASE)


def _pointed_at(inside: str, by_the_dictionary: bool) -> tuple[str, ...]:
    """The words a form's description points at.

    A description the dictionary wrote marks them, and only they count: "second-person
    singular voseo imperative" mentions the word "voseo", which is a term of grammar there
    and not what "está" is a form of. One written by hand marks nothing, and every word of
    the language it mentions is taken."""
    marked: list[str] = []
    position = 0
    while (opening := _LEMMA_SPAN.search(inside, position)) is not None:
        _, lemma, rest = _span_parts(inside, opening)
        marked.extend(base for found in _MENTIONED_WORD.finditer(lemma) if (base := _mentioned_word(found)))
        position = len(inside) - len(rest) if rest else len(inside)
    if not marked and not by_the_dictionary:
        marked = [base for found in _MENTIONED_WORD.finditer(inside) if (base := _mentioned_word(found))]
    return tuple(dict.fromkeys(marked))


def _said(markup: str) -> str:
    """What a piece of a definition says, without the notes that are not part of its meaning."""
    text = _EDITORS_QUESTION.sub(" ", _plain(markup))
    text = _GAP.sub("…", text)
    previous = None
    while previous != text:
        previous, text = text, _SQUARE_NOTE.sub(" ", text)
    return _SPACES.sub(" ", text).strip()


def points_at_a_form(text: str) -> bool:
    """Whether a line only names another word ("plural of chat", "inflection of der:").

    What it says in brackets does not count: "my (used before masculine nouns regardless of
    gender)" and "well (adverbial form of bueno)" are meanings."""
    while (bare := _REMARK.sub("", text)) != text:
        text = bare  # brackets inside brackets too: "first (ordinal form of um (“one”))"
    return bool(INFLECTION_LIST.search(text) or FORM_POINTER.search(text))


# Another way of writing a word, mostly one no longer in use: "kan" is a superseded spelling
# of "khan" and, far more often, a form of "kunne". Such a line waits behind the others.
_OTHER_SPELLING = re.compile(
    r"\b(?:alternative|obsolete|archaic|dated|rare|superseded|nonstandard|uncommon|former|eye dialect|"
    r"pronunciation)\b[^;]*\b(?:spelling|form|variant)s? of\b|\bmisspelling of\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class _Sense:
    text: str
    # "gloss"; "remark" (a sentence about the word); "pointer" (only names another word);
    # "letter"; or "note" (an editor's request, never shown).
    kind: str = "gloss"
    bases: tuple[str, ...] = ()
    form: str = ""
    part: str = ""  # the part of speech it stands under on the page

    @property
    def weak(self) -> bool:
        return bool(self.form and _OTHER_SPELLING.search(self.form))


def _only_sends_on(markup: str) -> bool:
    """Whether a piece of a definition only sends the reader to another page: ": see -는
    (-neun)", "see kaum non (“those who ...”)". "see haber de, to have to" gives a meaning."""
    start = _SEE_START.match(markup)
    if start is None or not _WORD_OF_THE_LANGUAGE.search(markup, start.end()):
        return False
    rest = _plain(_WORD_OF_THE_LANGUAGE.sub(" ", markup[start.end() :]))
    while (bare := _REMARK.sub(" ", rest)) != rest:
        rest = bare  # in brackets: how the other word is read, and what it means
    return not _has_words(rest)


def _span_parts(markup: str, opening: re.Match) -> tuple[str, str, str]:
    """What stands before, inside and after the span that opens at ``opening``."""
    depth = 1
    for tag in _SPAN_TAG.finditer(markup, opening.end()):
        depth += -1 if tag.group(1) else 1
        if depth == 0:
            return markup[: opening.start()], markup[opening.end() : tag.start()], markup[tag.end() :]
    return markup[: opening.start()], markup[opening.end() :], ""


def _has_words(text: str) -> bool:
    return any(char.isalnum() for char in text)


def _is_remark(text: str) -> bool:
    """A full sentence about the word ("The prepositional case is never used without a
    preposition."), where a meaning is a few words with no full stop. The notes under a
    table of forms arrive as definitions and read like this. "I; the first-person singular
    pronoun, used by a speaker." opens with its meaning and is one."""
    if not (text[:1].isupper() and text.endswith(".")) or text.endswith("etc."):
        return False
    return len(re.split(r"[;,:]", text, maxsplit=1)[0].split()) >= 4


def _tidy_gloss(text: str) -> str:
    """A meaning without the full stop some pages end it with ("one; the cardinal number 1."),
    and with nothing in its brackets that would be read as the start of another sense."""
    if text.endswith(".") and not text.endswith(("..", "etc.")) and not re.search(r"\.[A-Za-z]\.$", text):
        text = text[:-1].rstrip()
    text = _ALL_SENSES.sub("", text)  # "year (all senses)": the editors' shorthand, not a remark
    text = text.rstrip(" ,:;")  # "up to (a certain threshold),:" where an example followed
    text = _SPACE_BEFORE_COMMA.sub(r"\1", text)  # "to know , be aware of", where a note was taken out
    text = _PLACEHOLDER.sub(r"(\1)", text)  # "to be [something] and": the editors' stand-in for any word
    # Senses are kept apart with "; ": inside brackets it would cut one in two.
    text = _REMARK.sub(lambda found: found.group(0).replace(";", ","), text)
    # A sense that runs on is cut to its first parts, each sense on its own.
    senses = [fitting(sense) if len(without_usage_remarks(sense)) > LONGEST_SENSE else sense for sense in text.split("; ")]
    if len(senses) > 1 and not _DESCRIBES.search(senses[0]):
        # "you; the second-person singular personal pronoun": the translation, without
        # what is then said about the word.
        senses = [senses[0], *(sense for sense in senses[1:] if not _describes(sense))]
    return "; ".join(_said_once(_SENTENCE_START.sub(lambda start: start.group(0).lower(), sense)) for sense in senses)


def _said_once(sense: str) -> str:
    """A sense without a word it lists twice: "a lot of, much, many, a lot of" names one once."""
    if "(" in sense or ", " not in sense:
        return sense
    words = sense.split(", ")
    kept = list(dict.fromkeys(words))
    return ", ".join(kept) if len(kept) < len(words) else sense


def _joined(senses: list[str]) -> str:
    """Senses as one meaning, each part said once: "mine" and then "mine; the thing belonging
    to me" are "mine; the thing belonging to me"."""
    parts: list[str] = []
    for sense in senses:
        parts.extend(part for part in sense.split("; ") if part and part not in parts)
    return "; ".join(parts)


def _gloss_after(tail: str, marks: str = ":;") -> str:
    """A meaning written after a description: "plural of le: the" -> "the"."""
    rest = _LEADING_BRACKETS.sub("", tail)
    found = re.search(rf"[{marks}]\s*(.+)$", rest, re.DOTALL)
    gloss = found.group(1).strip(" .;:,") if found else ""
    if not found and marks == ":;" and rest.startswith(","):
        # "apocopic form of tuyo, your": the meaning follows a comma, where what follows is
        # not more description ("feminine of beau, used before a vowel").
        gloss = rest.strip(" .;:,")
        if _EXPLAINING.search(gloss) or len(gloss.split()) > 8:
            return ""
    # "reflexive case of han; compare himself": the English word it is like is its meaning.
    gloss = re.sub(r"^(?:compare|cf\.)\s+(?=[a-z])", "", gloss)
    # "contraction of de + a; feminine singular of do" goes on describing: no meaning yet.
    return gloss if _has_words(gloss) and not _POINTER_START.search(gloss) else ""


def _wiktionary_sense(markup: str, part_of_speech: str, first: bool = True) -> _Sense | None:
    """One definition as the app can use it, or None when it says nothing on its own.

    ``first`` is whether it is the first definition under its part of speech: that one is
    always a definition, where a later one may be a note from under a table."""
    markup = _UNSPOKEN.sub("", markup)
    heads_a_list = _NESTED_LIST.search(markup) is not None
    while _NESTED_LIST.search(markup):
        markup = _NESTED_LIST.sub(" ", markup)  # the forms listed under "inflection of der:"
    while (question := _MAINTENANCE_SPAN.search(markup)) is not None:
        before, _, after = _span_parts(markup, question)
        markup = f"{before} {after}"
    text = _said(markup)
    if not _has_words(text) or _only_sends_on(markup):
        return None
    if EDITOR_NOTE.search(text):
        return _Sense(text, kind="note")
    writing = part_of_speech.strip().lower() in _WRITING_PARTS
    in_italics = _ITALIC_START.match(markup) is not None
    markup = _italics_as_description(markup)

    opening = _MENTION_SPAN.search(markup)
    if opening is not None:
        before, inside, after = _span_parts(markup, opening)
        # "them (short accusative plural of on)": the bracket goes with what it held.
        head = _OPENED_BRACKET.sub("", _said(before).strip(" ;:,")).strip(" ;:,")
        said = _plain(inside)
        marked_form = "form-of-definition" in opening.group(0)
        bases = _pointed_at(inside, marked_form)
        if marked_form or (bases and _POINTER_START.search(said)):
            if _has_words(head):
                return _Sense(_tidy_gloss(head))  # "that; whom; accusative masculine singular of der"
            gloss = "" if _only_sends_on(after) else _gloss_after(_said(after))
            if not gloss and (quoted := _GLOSS_SPAN.search(inside)) is not None:
                gloss = _plain(_span_parts(inside, quoted)[1])  # masculine plural of el (“the”)
            form = said.strip(" :")
            if gloss:
                return _Sense(_tidy_gloss(gloss), bases=bases, form=form)
            if not bases:
                return None  # one line of a list of forms ("accusative masculine singular")
            return _Sense(text.strip(" :"), kind="pointer", bases=bases, form=form)
        if writing or LETTER_SENSE.search(said):
            return _Sense(text, kind="letter")
        # A description in place of a translation, with the translation beside it:
        # "masculine singular definite article; the", "of; 's; used after the thing owned".
        if _has_words(head):
            return _Sense(_tidy_gloss(head))
        tail = _said(after)
        gloss = _gloss_after(tail, marks=":;,")
        if not gloss and (bracketed := re.fullmatch(r"\(([^()]+)\)", tail.strip(" .;:,"))) is not None:
            gloss = bracketed.group(1).strip()  # "forms the perfect aspect (have)"
        if not gloss and said.rstrip().endswith(".") and len(tail.split()) <= 8 and not _EXPLAINING.search(tail):
            gloss = tail.strip(" .;:,")  # "Used as a copula. to be"
        if not gloss and said.rstrip().endswith(":") and not _EXPLAINING.search(tail):
            gloss = tail.strip(" .;:,")  # "The third-person plural pronoun: they"
        if _has_words(gloss):
            return _Sense(_tidy_gloss(gloss))
        if not _has_words(tail):
            # A description and nothing else ("Denotes absolute time."). Over a list of
            # senses it is their heading, and they follow as definitions of their own.
            return None if heads_a_list else _Sense(_tidy_gloss(text), kind="remark")
    if writing or LETTER_SENSE.search(text):
        return _Sense(text, kind="letter")
    start = _POINTER_START.match(text)
    if start is not None and (in_italics or _MARKED_AFTER_OF.search(markup)):
        # Written by hand, with the meaning after it: "comparative form of mycket, used in
        # the comparative of certain adjectives; more".
        gloss = _gloss_after(text[start.end() :])
        if gloss:
            return _Sense(_tidy_gloss(gloss))
    if points_at_a_form(text):
        # Written out without the dictionary's own marks: the word after "of" is the other word.
        named = re.search(r"\bof:?\s+([^\s:;,()“”]+)", text)
        bases = (_STRESS_MARK.sub("", named.group(1)),) if named else ()
        return _Sense(text.strip(" :"), kind="pointer", bases=bases, form=text.strip(" :"))
    return _Sense(text, kind="remark") if not first and _is_remark(text) else _Sense(_tidy_gloss(text))


def _language_entries(payload: dict, language: str) -> list[list[dict]]:
    """The page's entries for a language: one list for each name it may be filed under."""
    every = [entry for group in payload.values() if isinstance(group, list) for entry in group if isinstance(entry, dict)]
    found = [
        [entry for entry in every if entry.get("language") == name]
        for name in WIKTIONARY_LANGUAGE_NAMES.get(language, ())
    ]
    found += [
        [entry for entry in payload.get(key) or [] if isinstance(entry, dict)]
        for key in WIKTIONARY_LANGUAGE_KEYS.get(language, (language,))
    ]
    return [entries for entries in found if entries]


def _part_key(part: object) -> str:
    """A part of speech as two pages would both name it: a participle's verb is a "Verb"."""
    key = str(part or "").strip().lower()
    # "mia" stands under Pronoun alone, and is "my" as much as "mine": a word that is one
    # of the two is the other too.
    return {"participle": "verb", "proper noun": "noun", "pronoun": "determiner"}.get(key, key)


def parse_wiktionary(payload: object, language: str, part: str | None = None) -> WordEntry | None:
    """A word's entry from Wiktionary's answer: its meanings first, then what it is a form of,
    and last the letter of the alphabet it may also be.

    With ``part``, only what the page says of the word as that part of speech (or one of
    several, "Determiner|Pronoun"): a page holds every word written the same, and "sons" is
    the plural of the noun "son" (sound), not of the "son" that means "his"."""
    if not isinstance(payload, dict):
        return None
    wanted = {_part_key(each) for each in part.split("|")} if part else set()
    for entries in _language_entries(payload, language):
        if wanted:
            entries = [entry for entry in entries if _part_key(entry.get("partOfSpeech")) in wanted]
        senses: list[_Sense] = []
        under: dict[str, list[str]] = {}  # the parts of speech each line stands under
        for entry in entries:
            part_of_speech = str(entry.get("partOfSpeech") or "")
            first_of_part = True
            for definition in entry.get("definitions") or []:
                markup = str(definition.get("definition") or "") if isinstance(definition, dict) else ""
                sense = _wiktionary_sense(markup, part_of_speech, first_of_part)
                if sense is None:
                    continue
                first_of_part = False
                if sense.kind == "note":
                    continue
                if sense.text not in under:
                    senses.append(replace(sense, part=part_of_speech))
                # The same line under two headings ("feminine singular of mio", as a
                # determiner and as a pronoun) is kept once and counts for both.
                if part_of_speech and part_of_speech not in under.setdefault(sense.text, []):
                    under[sense.text].append(part_of_speech)

        def of(kind: str, weak: bool) -> list[_Sense]:
            return [sense for sense in senses if sense.kind == kind and sense.weak == weak]

        # A sentence about the word stands in for a meaning only where the page has no other
        # (Portuguese "o" is "the", and then a dozen lines on when "the" is said), and
        # another spelling's meaning ("khan") comes after the word's own.
        real = (of("gloss", False) or of("remark", False)) + of("gloss", True)
        pointers = of("pointer", False) + of("pointer", True)
        # What is shown is the best the page has: its meanings, or else what it is a form
        # of, or else the letter it is. A meaning is not followed by "plural of ..." or by
        # the letter's description.
        shown = real or pointers or of("letter", False)
        if not shown:
            continue
        first = shown[0]
        # "les" is "the", and a form of "le": said on the card as its dictionary form. A
        # contraction is a word of its own ("du" is not a form of "de").
        # So is the short form a word takes before a noun: "mi" is not a form of "mío" to learn.
        own_word = re.search(r"\b(?:contraction|apocopic)\b", first.form, re.IGNORECASE)
        one_base = first.bases[0] if len(first.bases) == 1 and not own_word else None
        # The words it is a form of are looked up too: "får" is a sheep, and far more often
        # a form of "få", to get. Where the page names them before any meaning of its own
        # ("die": a form of "der", and only then "which"), that word's meaning comes first.
        told = [sense for sense in senses if sense.kind in ("gloss", "remark", "pointer") and not sense.weak]
        own_first = next((index for index, sense in enumerate(told) if sense.kind != "pointer"), None)
        named: dict[str, str] = {}
        parts: dict[str, list[str]] = {}
        for sense in of("pointer", False) if real else pointers:
            for base in sense.bases:
                named.setdefault(base, sense.form or sense.text)
                # "pronominal adverb of mit": an adverb made from another kind of word, so
                # the word it comes from is not looked for among the adverbs.
                made_from_another = re.search(r"\badverb(?:ial)?\b", sense.form or sense.text, re.IGNORECASE)
                listed = parts.setdefault(base, [])
                if not made_from_another:
                    listed.extend(each for each in under.get(sense.text, []) if each not in listed)
        return WordEntry(
            meaning=_joined([sense.text for sense in shown[:MAX_MEANINGS]]),
            source="Wiktionary",
            glosses=tuple(sense.text for sense in shown[:MAX_GLOSSES]),
            dictionary_form=one_base if real else None,
            form_of=first.form if real and one_base else None,
            points_to=tuple(named)[:MAX_BASES],
            points_as=tuple(named.values())[:MAX_BASES],
            points_part=tuple("|".join(listed) for listed in parts.values())[:MAX_BASES],
            points_first=bool(real) and own_first not in (None, 0),
            only_points=not real and bool(pointers),
        )
    return None


def _own_japanese(word: str) -> WordEntry | None:
    """The word from the server's own copy of JMdict, the dictionary Jisho is built on."""
    try:
        found = japanese_dictionary.search(word)
    except Exception:  # noqa: BLE001 - a broken data file must not take word look-ups down
        logger.warning("The Japanese dictionary could not be read", exc_info=True)
        return None
    entry = parse_jisho(found, word) if found else None
    if entry is None:
        return None
    named = tuple(replace(other, source="JMdict") for other in entry.alternatives)
    return replace(entry, source="JMdict", alternatives=named)


async def _lookup_japanese(client: httpx.AsyncClient, word: str, *, jisho_only: bool = False) -> WordEntry | None:
    # Answered here when the word is in the dictionary as written. Jisho is still asked for
    # the rest: it reads conjugated forms and slang.
    own = None if jisho_only else await run_in_threadpool(_own_japanese, word)
    if own is not None:
        return own
    response = await client.get(JISHO_SEARCH_URL, params={"keyword": word}, headers=_headers())
    if response.status_code >= 500 or response.status_code == 429:
        response.raise_for_status()  # no answer, which is not "no such word": not remembered
    if response.is_error:
        return None
    return parse_jisho(response.json(), word)


def _wiktionary_headers() -> dict[str, str]:
    """Wikimedia asks callers to say who they are and where to reach them; callers that do
    not are held to a far lower limit."""
    settings = get_settings()
    home = (settings.public_api_url or "").rstrip("/")
    contact = settings.support_email or (f"{home}/privacy" if home else "language learning app")
    return {"User-Agent": f"MimicLyrics/1.0 ({contact})"}


# Words written with their article or pronoun joined on: l'amour, d'accord, qu'il, dell'anima.
_ELIDED = re.compile(r"^[^\W\d_]{1,7}'(?=[^\W\d_])")


def _wiktionary_candidates(word: str, language: str) -> list[str]:
    """The spellings to ask for, most likely first."""
    word = word.replace("’", "'").replace("ʼ", "'")
    small = in_small_letters(word, language)  # Turkish "İçin" is "için", not "i̇çin"
    candidates = [word] if word == small else [word, small]
    if language == "ko":
        candidates += korean_stems(word)[:3]
    elif language == "de":
        if word[:1].islower():
            candidates.append(word.capitalize())  # German nouns are filed with a capital
        if "ss" in word.lower():
            candidates.append(word.lower().replace("ss", "ß"))  # "heisst", as Swiss lyrics write "heißt"
    if language in ("fr", "it") and _ELIDED.match(word):
        candidates.append(_ELIDED.sub("", word).lower())  # l'amour is found under amour
    if word[:1].islower():
        candidates.append(with_a_capital(word, language))  # a name, in lyrics written without capitals: "paris"
    return list(dict.fromkeys(candidates))


async def _wiktionary_page(client: httpx.AsyncClient, title: str) -> object | None:
    """The definitions on one page, or None when there is no such page."""
    url = WIKTIONARY_DEFINITION_URL.format(word=quote(title, safe=""))
    response = await client.get(url, headers=_wiktionary_headers())
    if response.status_code == 404:
        return None
    # "Too many requests" is no answer: raised, so it is not remembered as "no such word".
    response.raise_for_status()
    return response.json()


_SMALL_WORDS = frozenset({"to", "a", "an", "the", "of", "or", "and", "sth", "sb", "something", "someone", "one's"})


def _words_of(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z']+", text.lower()) if word not in _SMALL_WORDS}


def _checked_for_part(senses: list[str], own: tuple[str, ...]) -> list[str]:
    """The checked senses that are this kind of word.

    ``own`` is what the dictionary says of the word as the part of speech a form was found
    under. French "son" is checked as "his, her, its; sound", and "sons" is the plural of
    the noun: "sound" is its meaning, and "his" is not. A checked meaning that says nothing
    of the noun at all ("personne": nobody) leaves none, and the dictionary's own stands.
    """
    known = set().union(*(_words_of(gloss) for gloss in own[:MAX_GLOSSES])) if own else set()
    return [sense for sense in senses if _words_of(sense) & known]


async def _base_entry(
    client: httpx.AsyncClient, base: str, language: str, seen: set[str], part: str | None = None
) -> tuple[str, WordEntry] | None:
    """The word a form points at, with its meaning: (dictionary form, entry).

    ``part`` is the part of speech the form was found under, and the word is read as that
    part where its page has it: "seinen" is a form of the "sein" that means "his", which
    stands on its page after the verb "to be". Where that word is itself only a form
    ("dies": another form of "dieses", which is a form of "dieser"), the word it points at
    is taken, one step further and no more.
    """
    for _ in range(2):
        if base.lower() in seen:
            return None
        seen.add(base.lower())
        entry, of_part = await _page_entry_as(client, base, language, part)
        checked = fixed_meaning(base, language)
        if checked is not None:
            # The word it is a form of is one whose meaning was checked by hand.
            senses = checked[0].split("; ")
            rest = () if entry is None or entry.only_points else entry.glosses
            if of_part and rest:
                if checked[1] and checked[1].lower() not in {word.lower() for word in entry.points_to}:
                    # Checked as a form of another word ("kan": can, of "kunnen"), and this
                    # is a form of the word of its own written the same ("kannen": jugs).
                    return base, entry
                senses = _checked_for_part(senses, rest)
                if not senses:
                    return base, entry  # checked as another kind of word than this form is
            # Checked as a form itself ("parti": to leave, of "partir"): that word is the lemma.
            return checked[1] or base, WordEntry(
                meaning="; ".join(senses), source=CHECKED_BY_HAND, glosses=(*senses, *rest)[:MAX_GLOSSES]
            )
        if entry is None:
            return None
        if not entry.only_points:
            return base, entry
        if not entry.points_to:
            return None
        base = entry.points_to[0]
    return None


async def _followed(client: httpx.AsyncClient, pointer: WordEntry, title: str, language: str) -> WordEntry:
    """The entry with the words it is a form of looked up.

    A page that only says "plural of chat" is answered with the meaning of "chat". A form of
    two words ("vendo": of "ver" and of "vender") keeps the second as another word written
    the same, and so does a page with a meaning of its own ("får": a sheep, and a form of
    "få"): the line a word is sung in chooses between them.
    """
    found: list[WordEntry] = []
    seen = {title.lower()}
    parts = (*pointer.points_part, *[""] * len(pointer.points_to))
    for base, said, part in zip(pointer.points_to, pointer.points_as, parts, strict=False):
        reached = await _base_entry(client, base, language, seen, part or None)
        if reached is None:
            continue  # the other word is not there, or leads nowhere
        lemma, entry = reached
        found.append(
            replace(
                entry,
                dictionary_form=lemma,
                form_of=(said or f"form of {base}") if lemma == base else f"form of {lemma}",
                alternatives=(),
                points_to=(),
                points_as=(),
                points_part=(),
                points_first=False,
                only_points=False,
            )
        )
    own = replace(pointer, points_to=(), points_as=(), points_part=())
    if not found:
        return own
    if pointer.only_points:
        return replace(found[0], alternatives=tuple(found[1:]))
    if pointer.points_first:
        return replace(found[0], alternatives=(*found[1:], own))
    return replace(own, alternatives=tuple(found))


def _split_page_title(title: str, language: str) -> str | None:
    """Where Wiktionary keeps a language's entry when a page grew too long to be one page:
    "a" has only English, and Spanish is on "a/languages M to Z"."""
    names = WIKTIONARY_LANGUAGE_NAMES.get(language)
    if not names or len(title) > 2:
        return None
    return f"{title}/languages {'A to L' if names[0][:1].upper() <= 'L' else 'M to Z'}"


def _read_page(payload: object, language: str, part: str | None) -> tuple[WordEntry | None, bool]:
    """A page's entry, and whether it is only what the page says of the word as ``part``.

    The page is read for that part of speech where it has it, and whole where it has not."""
    of_part = parse_wiktionary(payload, language, part) if part else None
    return (of_part, True) if of_part is not None else (parse_wiktionary(payload, language), False)


async def _page_entry_as(
    client: httpx.AsyncClient, title: str, language: str, part: str | None
) -> tuple[WordEntry | None, bool]:
    """What one page says of a word in this language, as a part of speech where it can."""
    # From the server's own copy of Wiktionary where the language is loaded, where a word
    # stands under its own spelling however long its page grew.
    kept, payload = await wiktionary_store.page(title, language)
    if not kept:
        payload = await _wiktionary_page(client, title)
    if payload is None:
        return None, False
    entry, of_part = _read_page(payload, language, part)
    if entry is None and not kept and (elsewhere := _split_page_title(title, language)):
        rest = await _wiktionary_page(client, elsewhere)
        entry, of_part = _read_page(rest, language, part) if rest is not None else (None, False)
    return entry, of_part


async def _page_entry(client: httpx.AsyncClient, title: str, language: str) -> WordEntry | None:
    """What one page says of a word in this language."""
    return (await _page_entry_as(client, title, language, None))[0]


async def _entry_under(client: httpx.AsyncClient, candidate: str, word: str, language: str) -> WordEntry | None:
    """The word's entry as found under one spelling of it, or None when that page has none."""
    entry = await _page_entry(client, candidate, language)
    if entry is None:
        return None
    if entry.points_to:
        entry = await _followed(client, entry, candidate, language)
    elif candidate != word and candidate.lower() != word.lower() and entry.dictionary_form is None:
        # Found under another spelling (amour for l'amour): that is its dictionary form.
        entry = replace(entry, dictionary_form=candidate)
    if candidate.lower() != word.lower() and fixed_meaning(candidate, language) is not None:
        # And what was checked by hand for that spelling is its meaning: "l'a" is "a".
        entry = with_fixed_meaning(entry, candidate, language)
        if entry.dictionary_form is None:
            entry = replace(entry, dictionary_form=candidate, form_of=f"form of {candidate}")
    return entry


async def _lookup_wiktionary(client: httpx.AsyncClient, word: str, language: str) -> WordEntry | None:
    if language == "ko" and is_korean_word(word):
        return await _lookup_korean(client, word)
    for candidate in _wiktionary_candidates(word, language):
        entry = await _entry_under(client, candidate, word, language)
        if entry is not None:
            return entry
    return None


# --- Korean: a word is sung with its ending ---------------------------------------------------
#
# The dictionary lists 사랑하다 and 사랑, and a song has 사랑했어요 and 사랑을. A word is read by
# its ending (korean.py), which gives the words it could be a form of. The dictionary is asked
# once which of those it has, and whether it has the word as it is sung: a page of its own is
# the answer, and otherwise the likeliest word it is a form of.

_VERB_PARTS = "Verb|Adjective"
# What a page is filed under says, without the page being read, whether a verb or an
# adjective stands on it.
_KOREAN_VERBS = ("Category:Korean verbs", "Category:Korean adjectives")
# Beside the likeliest reading, the others that cover as much of the word are kept as words
# written the same (들어: 듣다, to hear, and 들다, to hold), for the line to choose between.
MAX_KOREAN_READINGS = 3
MAX_KOREAN_PAGES = 4  # pages read for one word, each a request the listener waits for


class _KoreanPage(NamedTuple):
    title: str  # the page a title leads to: its own, or the one the dictionary sends it on to
    verb: bool  # a Korean verb or adjective stands on it


async def _korean_pages(client: httpx.AsyncClient, titles: list[str]) -> dict[str, _KoreanPage]:
    """The titles the dictionary has a page for, asked in one request.

    Some forms are filed under the word they are a form of (가세요 leads to 가다): the page
    read under such a title is that word's, and here is where it says so."""
    response = await client.get(
        WIKTIONARY_API_URL,
        params={
            "action": "query",
            "format": "json",
            "formatversion": "2",
            "redirects": "1",
            "prop": "categories",
            "cllimit": "max",
            "clcategories": "|".join(_KOREAN_VERBS),
            "titles": "|".join(titles),
        },
        headers=_wiktionary_headers(),
    )
    response.raise_for_status()  # no answer is not "no such words": raised, so it is not remembered
    payload = response.json()
    query = (payload.get("query") or {}) if isinstance(payload, dict) else {}
    leads_to = {
        str(each.get("from")): str(each.get("to")) for each in query.get("redirects") or [] if isinstance(each, dict)
    }
    there = {
        str(page.get("title")): bool(page.get("categories"))
        for page in query.get("pages") or []
        if isinstance(page, dict) and page.get("title") and not page.get("missing") and not page.get("invalid")
    }
    found: dict[str, _KoreanPage] = {}
    for title in titles:
        page = leads_to.get(title, title)
        if page in there:
            found[title] = _KoreanPage(page, there[page])
    return found


def _checked_verb(lemma: str) -> str | None:
    """The meaning checked by hand for a verb in its dictionary form (있다)."""
    checked = fixed_meaning(lemma, "ko")
    return checked[0] if checked is not None and not checked[1] else None


async def _korean_verb(client: httpx.AsyncClient, lemma: str) -> WordEntry | None:
    """A verb or adjective by its dictionary form, as the answer for a form of it."""
    entry, of_part = await _page_entry_as(client, lemma, "ko", _VERB_PARTS)
    if entry is not None and of_part and entry.only_points and entry.points_to:
        # Listed as another spelling of a verb ("alternative form of ..."): that verb.
        reached = await _base_entry(client, entry.points_to[0], "ko", {lemma.lower()}, _VERB_PARTS)
        if reached is None:
            return None
        lemma, entry = reached
    elif entry is None or not of_part or entry.only_points:
        return None  # the page has no verb on it: the word is not this verb's form
    checked = _checked_verb(lemma)
    if checked is not None and entry.source != CHECKED_BY_HAND:
        senses = checked.split("; ")
        entry = WordEntry(meaning=checked, source=CHECKED_BY_HAND, glosses=(*senses, *entry.glosses)[:MAX_GLOSSES])
    return replace(
        entry,
        dictionary_form=lemma,
        form_of=f"form of {lemma}",
        alternatives=(),
        points_to=(),
        points_as=(),
        points_part=(),
        points_first=False,
        only_points=False,
    )


def _korean_readings(word: str, pages: dict[str, _KoreanPage]) -> list[NounReading | VerbReading]:
    """The word's readings that the dictionary has a word for, likeliest first."""
    nouns: list[NounReading] = []
    verbs: dict[str, VerbReading] = {}

    def verb(lemma: str, size: int, weak: bool = False) -> None:
        if lemma not in verbs or size < verbs[lemma].size:
            verbs[lemma] = VerbReading(lemma, size, weak)

    for reading in verb_readings(word):
        page = pages.get(reading.lemma)
        if page is not None and page.verb:
            verb(page.title, reading.size, reading.weak)
    for reading in noun_readings(word):
        page = pages.get(reading.stem)
        if page is None:
            continue
        if page.verb and page.title != reading.stem:
            verb(page.title, reading.size)  # 살아도: 살아 is filed under 살다, so this is 살다
        else:
            nouns.append(reading)
    own = pages.get(word)
    if own is not None and own.verb and own.title != word:
        # Filed under a verb the endings do not lead back to: the dictionary knows better.
        verbs.setdefault(own.title, VerbReading(own.title, 0))
    return likely_first(nouns, list(verbs.values()))


async def _lookup_korean(client: httpx.AsyncClient, word: str) -> WordEntry | None:
    titles = [word, *(each.stem for each in noun_readings(word)), *(each.lemma for each in verb_readings(word))]
    try:
        pages = await _korean_pages(client, list(dict.fromkeys(titles)))
    except httpx.HTTPError:
        # The word's own page can still be read. Without one, the question stays open.
        entry = await _entry_under(client, word, word, "ko")
        if entry is None:
            raise
        return entry
    own = pages.get(word)
    if own is not None and not (own.verb and own.title != word):
        # A word the dictionary lists as it is sung: 사랑, 그래, 해.
        entry = await _entry_under(client, own.title, word, "ko")
        if entry is not None:
            return entry
    found: list[WordEntry] = []
    size = None
    for reading in _korean_readings(word, pages)[:MAX_KOREAN_PAGES]:
        if found and (reading.size != size or len(found) == MAX_KOREAN_READINGS):
            break  # covers less of the word than the reading already found
        if isinstance(reading, VerbReading):
            entry = await _korean_verb(client, reading.lemma)
        else:
            entry = await _entry_under(client, pages[reading.stem].title, word, "ko")
        if entry is None or any(entry.meaning == other.meaning for other in found):
            continue
        found.append(replace(entry, alternatives=()) if found else entry)
        size = reading.size
    if not found:
        return None
    return replace(found[0], alternatives=(*found[0].alternatives, *found[1:])[:MAX_ALTERNATIVES])


def with_fixed_meaning(entry: WordEntry | None, word: str, language: str) -> WordEntry | None:
    """The entry led by the meaning checked by hand for this word, where it has one.

    The dictionary's own answer, and the words it had beside it, stay as other words written
    the same: the line a word is sung in can still choose one of them.
    """
    checked = fixed_meaning(word, language)
    if checked is None:
        return entry
    meaning, base = checked
    others = () if entry is None else (replace(entry, alternatives=()), *entry.alternatives)
    return WordEntry(
        meaning=meaning,
        reading=entry.reading if entry is not None else None,
        dictionary_form=base,
        source=CHECKED_BY_HAND,
        glosses=tuple(meaning.split("; ")),
        alternatives=others[:MAX_ALTERNATIVES],
        form_of=f"form of {base}" if base else None,
    )


async def lookup_entry(
    client: httpx.AsyncClient, word: str, language: str, *, jisho_only: bool = False
) -> WordEntry | None:
    """The entry for a word, asked of its dictionary now: nothing is remembered, and a failed
    request is raised. ``lookup_word`` is this with a memory and without the errors.
    ``jisho_only`` asks Jisho even for a Japanese word the server's own dictionary has: what
    cards were made from before that dictionary was added."""
    if language == "zh":
        from app.services.chinese import lookup_chinese  # a local dictionary, no request made

        entry = lookup_chinese(word)
    elif language == "ja":
        entry = await _lookup_japanese(client, word, jisho_only=jisho_only)
    else:
        entry = await _lookup_wiktionary(client, word, language)
    return with_fixed_meaning(entry, word, language)


async def lookup_word(word: str, language: str) -> WordEntry | None:
    """Dictionary entry for a single word, or None when nothing was found or the service failed."""
    cleaned = word.strip().strip(_EDGE_PUNCTUATION)
    if not cleaned:
        return None
    key = (language, cleaned)
    if key in _cache:
        return _cache[key]

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            entry = await lookup_entry(client, cleaned, language)
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Dictionary look-up failed (%s): %r", language, exc)
        # Not cached: the service may be back in a moment. A meaning checked by hand needs
        # no dictionary.
        return with_fixed_meaning(None, cleaned, language)

    if len(_cache) >= MAX_CACHE_ENTRIES:
        _cache.clear()
    _cache[key] = entry
    return entry
