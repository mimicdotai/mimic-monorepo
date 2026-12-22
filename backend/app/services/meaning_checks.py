"""Checks on a word's meaning as a card would show it.

A dictionary's first line is not always something a learner can use. It may only point at
another form ("plural of chat"), describe a letter of the alphabet, be a note for the
dictionary's own editors, carry a grammar label, or be an old sense of the word. These checks
say in plain words what looks wrong. They read the text only, so they can be run over common
words (``scripts/dictionary_sweep.py``), over saved cards and over reported ones.
"""

import re

from app.services.dictionary import EDITOR_NOTE as _EDITOR_NOTE
from app.services.dictionary import LETTER_SENSE as _LETTER
from app.services.dictionary import LONGEST_SENSE, WordEntry, points_at_a_form

NO_ENTRY = "not in the dictionary"
NO_MEANING = "no meaning"
FORM_POINTER = "only points at another form"
LETTER = "describes a letter, not the word"
EDITOR_NOTE = "a note for the dictionary's editors"
LABEL = "starts with a grammar or usage label"
OLD_SENSE = "an old or rare sense comes first"
NAME = "a name comes first"
LONG = "too long for a card"
EXPLAINS = "explains the word instead of translating it"
MARKUP = "left-over markup"
OTHER_WORD = "the dictionary answered with another word"
SEE_ANOTHER = "sends the reader to another word"

# What makes a meaning no use on a card. The rest only makes it untidy.
SERIOUS = frozenset({NO_MEANING, FORM_POINTER, LETTER, EDITOR_NOTE, SEE_ANOTHER})

LONGEST_MEANING = LONGEST_SENSE

_LEADING_LABEL = re.compile(r"^\s*\(([^()]{1,90})\)\s*\S")
# "(literary) but" opens with a label. "(once) again" and "(in the) past" open with words that
# may be left out, which is no fault.
_LABEL_WORDS = re.compile(
    r"(?:literary|colloquial|coll\.|dialect|dialectal|slang|formal|informal|honorific|humble|polite|vulgar|"
    r"figurative|figuratively|fig\.|transitive|intransitive|poetic|idiom|idiomatic|grammar|linguistics|bound form|"
    r"adverb|adjective|noun|verb|pronoun|conjunction|preposition|interjection|classifier|particle|prefix|suffix|"
    r"onom\.|abbr\.|loanword|neologism|derogatory|pejorative|euphemism|humorous|familiar|childish|"
    r"Internet slang|Tw|PRC|usually|chiefly|mainly|esp\.|also|and|or)",
    re.IGNORECASE,
)
_OLD_LABELS = re.compile(r"\b(?:archaic|obsolete|dated|rare|historical|no longer|old-fashioned)\b", re.IGNORECASE)
_NAME = re.compile(
    r"^\s*(?:an? )?(?:(?:male|female|unisex|masculine|feminine) )?(?:given name|surname|patronymic)\b"
    r"|^\s*(?:an? )?diminutive of the (?:male|female) given name",
    re.IGNORECASE,
)
_EXPLAINS = re.compile(
    r"^\s*(?:\([^()]*\)\s*)?(?:used (?:to|as|in|for|with|after|before|when)\b|indicat(?:es|ing)\b|express(?:es|ing)\b|"
    r"marks?\b|denot(?:es|ing)\b|introduc(?:es|ing)\b|emphasi[sz](?:es|ing)\b|forms?\s+(?:the|an?)\b|"
    r"(?:an? |the )?(?:\w+ )?(?:particle|suffix|prefix|marker|classifier|interjection|ending)\b)",
    re.IGNORECASE,
)
_MARKUP = re.compile(r"[\[\]{}<>]|&[a-z]+;|\(\s*\)|\s[,;:](?:\s|$)|↑|\^")
# "see -는 (-neun)", "see kaum non (“...”)": the word after "see" is one of the language's own.
# "see you later" and "see, look" are meanings.
_SEE_ANOTHER = re.compile(r"^see (?:also )?(?:[-‑–]\S|\S*[^\x00-\x7f]|[^;]*\(\s*“)", re.IGNORECASE)
_KANA_ONLY = re.compile(r"^[぀-ゟ゠-ヿー]+$")


def meaning_problems(meaning: str | None) -> list[str]:
    """What looks wrong with a meaning, going by its words alone. Nothing: an empty list."""
    text = " ".join((meaning or "").split())
    if not text:
        return [NO_MEANING]
    first = text.split("; ", 1)[0]
    found: list[str] = []
    if _EDITOR_NOTE.search(first):
        found.append(EDITOR_NOTE)
    if _LETTER.search(first):
        found.append(LETTER)
    elif points_at_a_form(first):
        found.append(FORM_POINTER)
    if _SEE_ANOTHER.search(first):
        found.append(SEE_ANOTHER)
    if _NAME.search(first):
        found.append(NAME)
    label = _LEADING_LABEL.match(first)
    if label and _OLD_LABELS.search(label.group(1)):
        found.append(OLD_SENSE)
    elif label and all(_LABEL_WORDS.fullmatch(part) for part in re.split(r"[,;/]\s*|\s+", label.group(1).strip()) if part):
        found.append(LABEL)
    if _EXPLAINS.search(first) and FORM_POINTER not in found and LETTER not in found:
        found.append(EXPLAINS)
    if len(first) > LONGEST_MEANING:
        found.append(LONG)
    if _MARKUP.search(first):
        found.append(MARKUP)
    return found


def serious(problems: list[str]) -> list[str]:
    """Of the problems found, the ones that make the meaning no use on a card."""
    return [problem for problem in problems if problem in SERIOUS]


def card_meaning(entry: WordEntry | None) -> str:
    """What a card shows for this entry when nothing else is known: its first sense."""
    return entry.first_sense if entry is not None else ""


def entry_problems(word: str, language: str, entry: WordEntry | None) -> list[str]:
    """What looks wrong with a dictionary's answer for a word."""
    if entry is None:
        return [NO_ENTRY]
    found = meaning_problems(card_meaning(entry))
    if language == "ja" and _answers_another_word(word, entry):
        found.append(OTHER_WORD)
    return found


def _answers_another_word(word: str, entry: WordEntry) -> bool:
    """A Japanese word sung in kana, answered with a word that is written in kanji, while the
    dictionary also has a word that is written in kana: that one is the likelier."""
    if not _KANA_ONLY.match(word) or entry.kana_word or entry.dictionary_form in (None, word):
        return False
    return any(other.kana_word for other in entry.alternatives)
