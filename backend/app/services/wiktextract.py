"""Wiktionary from the server's own copy: the Wiktextract edition of English Wiktionary.

Wiktextract (https://kaikki.org, Tatu Ylonen) publishes every Wiktionary entry as a line of
JSON. A language's file is loaded once into the ``wiktionary_words`` table, in a compact form,
and a word is then answered from there: no request to Wiktionary, no "too many requests".

An entry is handed on in the shape of the answer Wiktionary's own service gives for a page,
so the code that reads those answers (dictionary.parse_wiktionary) reads these unchanged.

Wiktionary's text is used under CC BY-SA 4.0, as the credits page says.
"""

import html
import re
from urllib.parse import quote

# Wiktextract's names for a part of speech, as the headings Wiktionary's service answers with.
PARTS = {
    "noun": "Noun",
    "verb": "Verb",
    "adj": "Adjective",
    "adv": "Adverb",
    "name": "Proper noun",
    "pron": "Pronoun",
    "prep": "Preposition",
    "postp": "Postposition",
    "conj": "Conjunction",
    "det": "Determiner",
    "article": "Article",
    "particle": "Particle",
    "intj": "Interjection",
    "num": "Numeral",
    "contraction": "Contraction",
    "phrase": "Phrase",
    "proverb": "Proverb",
    "prep_phrase": "Prepositional phrase",
    "adv_phrase": "Adverb",
    "suffix": "Suffix",
    "prefix": "Prefix",
    "infix": "Infix",
    "interfix": "Interfix",
    "circumfix": "Circumfix",
    "affix": "Affix",
    "character": "Letter",
    "symbol": "Symbol",
    "punct": "Punctuation mark",
    "classifier": "Classifier",
    "counter": "Counter",
    "abbrev": "Noun",
    "romanization": "Romanization",
    "root": "Root",
    "combining_form": "Combining form",
    "syllable": "Syllable",
}
MAX_SENSES = 12  # of one part of speech: the rest are rare senses nobody is shown
MAX_GLOSS = 300


def compact(entry: dict) -> dict | None:
    """What is kept of one line of a Wiktextract file: the part of speech and, for each
    sense, its wording and the words it is a form or another spelling of."""
    word, part = entry.get("word"), entry.get("pos")
    if not isinstance(word, str) or not word or not isinstance(part, str):
        return None
    senses = []
    for sense in entry.get("senses") or []:
        # Without the labels ("(transitive)", "(Spain)"), as Wiktionary's service answers.
        wording = sense.get("glosses") or sense.get("raw_glosses")
        if not wording:
            continue
        kept: dict = {"g": [str(text)[:MAX_GLOSS] for text in wording[:3]]}
        for key, short in (("form_of", "f"), ("alt_of", "a")):
            words = [
                item["word"]
                for item in sense.get(key) or []
                if isinstance(item, dict) and item.get("word")
            ]
            if words:
                kept[short] = words[:3]
        senses.append(kept)
        if len(senses) >= MAX_SENSES:
            break
    if not senses:
        return None
    return {"p": part, "s": senses}


_OF_WORD = " of {word}"


# The stress mark a dictionary puts over a Cyrillic word and nobody writes: the page of
# "го́род" is "город".
_STRESS = re.compile("(?<=[\u0400-\u04ff])[\u0300\u0301]")


# What a word is, written where its meaning would stand, with the meaning after it:
# "masculine singular definite article; the", "indicates reason; because, for". Wiktionary
# sets such a description in italics, which the file does not keep; it is put back, so the
# meaning is read as on the page: "the", "because, for".
_DESCRIBED = re.compile(
    r"^(?P<what>[^;:()]*\b(?:article|pronoun|particle|marker|determiner|conjunction|preposition|"
    r"auxiliary|copula|interjection)\b[^;:()]*"
    r"|(?:indicates|expresses|denotes|introduces|emphasi[sz]es)\b[^;:()]*)"
    r"(?P<rest>[;:]\s*\S.*)$",
    re.IGNORECASE | re.DOTALL,
)


# After the word a form is a form of: its meaning in quotes, with how it is read before it
# in some languages: " (“to be”)", " (dom, “house”)".
_QUOTED_MEANING = re.compile(r"^\s*\((?P<reading>[^()“”]*,\s*)?“(?P<meaning>[^“”]+)”\)")


_CONTRACTION = re.compile(
    r"^(?P<what>contraction of [^,;:]+?)(?:(?:,\s*literally|[;:])\s*(?P<meaning>.+))?$",
    re.IGNORECASE | re.DOTALL,
)


def _mention(word: str, code: str) -> str:
    shown = html.escape(word)
    page = quote(_STRESS.sub("", word).replace(" ", "_"), safe="")
    return (
        f'<span class="form-of-definition-link"><i class="Latn mention" lang="{code}">'
        f'<a rel="mw:WikiLink" href="/wiki/{page}" title="{shown}">{shown}</a></i></span>'
    )


def _definition(sense: dict, text: str, code: str) -> str:
    """One meaning as Wiktionary's service writes it: a form of another word is marked up
    as one, with the other word linked."""
    words = sense.get("f") or sense.get("a") or []
    for word in words:
        # "plural of casa", "inflection of casar:", "Alternative form of foo."
        found = re.search(rf"\bof {re.escape(word)}(?=$|[\s:;,.(])", text)
        if found:
            before, after = text[: found.start()], text[found.end() :]
            joined = _CONTRACTION.match(text)
            if joined and joined.end("what") >= found.end():
                # "contraction of von + dem, literally “from the, of the”": both words are
                # the description, and what follows them is the meaning.
                rest = html.escape(text[found.end() : joined.end("what")])
                meaning = (joined.group("meaning") or "").strip(' “”"')
                return (
                    '<span class="form-of-definition use-with-mention">'
                    f"{html.escape(before)} of {_mention(word, code)}{rest}</span>"
                    + (f": {html.escape(meaning)}" if meaning else "")
                )
            # "present of være (“to be”)": the other word's meaning, marked as the page marks it.
            quoted = _QUOTED_MEANING.match(after)
            meaning = ""
            if quoted:
                meaning = (
                    f" ({html.escape(quoted.group('reading') or '')}"
                    f'<span class="mention-gloss">{html.escape(quoted.group("meaning"))}</span>)'
                )
                after = after[quoted.end() :]
            return (
                '<span class="form-of-definition use-with-mention">'
                f"{html.escape(before)} of {_mention(word, code)}{meaning}</span>{html.escape(after)}"
            )
    described = _DESCRIBED.match(text)
    if described and 2 <= len(described.group("what").split()) <= 12:
        return f"<i>{html.escape(described.group('what'))}</i>{html.escape(described.group('rest'))}"
    return html.escape(text)


def _definitions(senses: list[dict], code: str) -> list[dict]:
    """A section's senses as definitions: senses under one heading ("inflection of casar:",
    then "third-person singular ..." and "second-person ...") become that heading and its
    list, as Wiktionary lays them out."""
    definitions: list[dict] = []
    parent: str | None = None
    children: list[str] = []

    def close() -> None:
        nonlocal parent, children
        if parent is not None:
            listed = "".join(f"<li>{child}</li>" for child in children)
            definitions.append(
                {"definition": parent + (f"<ol>{listed}</ol>" if listed else "")}
            )
        parent, children = None, []

    for sense in senses:
        wording = sense["g"]
        head = _definition(sense, wording[0], code)
        if len(wording) == 1:
            close()
            definitions.append({"definition": head})
            continue
        if head != parent:
            close()
            parent = head
        children.append(html.escape(wording[-1]))
    close()
    return definitions


def page(sections: list[dict], code: str, language_name: str) -> dict:
    """The stored entries of a word as the answer Wiktionary's service gives for its page."""
    answer = []
    for section in sections:
        definitions = _definitions(section["s"], code)
        if definitions:
            answer.append(
                {
                    "partOfSpeech": PARTS.get(
                        section["p"], section["p"].replace("_", " ").capitalize()
                    ),
                    "language": language_name,
                    "definitions": definitions,
                }
            )
    return {code: answer} if answer else {}
