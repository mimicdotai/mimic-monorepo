"""Japanese words and kanji from the server's own copy of JMdict and KANJIDIC.

The two dictionaries are carried as compact files (app/data/japanese, built by
scripts/build_japanese_dictionary.py) and unpacked once into a small SQLite file, so a word is
answered in well under a millisecond and without asking another site. A word that is not found
here (a conjugated form, slang) is still asked of Jisho.

JMdict and KANJIDIC are the property of the Electronic Dictionary Research and Development
Group and are used under its licence (CC BY-SA 4.0): https://www.edrdg.org/edrdg/licence.html
"""

import gzip
import json
import logging
import os
import sqlite3
import tempfile
import threading
import unicodedata
from pathlib import Path

logger = logging.getLogger(__name__)

DATA = Path(__file__).resolve().parent.parent / "data" / "japanese"
MAX_ENTRIES = 8
MAX_KANJI = 12
KANA_BONUS = 10
BASIC_WORD = 6
SENSE_WEIGHT = 4
SENSE_CAP = 12

_lock = threading.Lock()
_path: Path | None = None
_local = threading.local()

# JMdict's codes for a part of speech, named the way Jisho names them: the rest of the
# dictionary code reads those names.
_PARTS = {
    "pn": "Pronoun",
    "adj-i": "I-adjective",
    "adj-ix": "I-adjective",
    "adj-na": "Na-adjective",
    "adj-no": "Noun which may take the genitive case particle 'no'",
    "adj-pn": "Pre-noun adjectival",
    "cop": "Copula",
    "prt": "Particle",
    "conj": "Conjunction",
    "pref": "Prefix",
    "suf": "Suffix",
    "ctr": "Counter",
    "num": "Numeric",
    "exp": "Expressions (phrases, clauses, etc.)",
    "vs": "Suru verb",
    "vi": "Intransitive verb",
    "vt": "Transitive verb",
}
_KANA_ALONE = "Usually written using kana alone"
# Spellings kept only so a search finds the word; rare, irregular or outdated ones.
_SEARCH_ONLY = {"sK", "sk"}
_UNUSUAL = {"iK", "ik", "rK", "rk", "oK", "ok", "io"}


def _part(code: str) -> str | None:
    if code in _PARTS:
        return _PARTS[code]
    if code.startswith("adj"):
        return "Adjective"
    if code.startswith("adv"):
        return "Adverb"
    if code.startswith("aux"):
        return "Auxiliary"
    if code == "int":
        return None  # Jisho names no part of speech for an exclamation, and the reader expects that
    if code.startswith("n"):
        return "Noun"
    if code.startswith("v"):
        return "Verb"
    return None


def _edition() -> str:
    try:
        return (DATA / "EDITION").read_text().strip()
    except OSError:
        return "unknown"


def _build(target: Path) -> None:
    """Unpack the two files into a SQLite file at ``target``."""
    partial = target.with_name(f"{target.name}.{os.getpid()}.{threading.get_ident()}.partial")
    partial.unlink(missing_ok=True)
    db = sqlite3.connect(partial)
    try:
        db.executescript(
            "PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;"
            "CREATE TABLE entries (id INTEGER PRIMARY KEY, data TEXT NOT NULL);"
            "CREATE TABLE forms (form TEXT NOT NULL, entry_id INTEGER NOT NULL);"
            "CREATE TABLE kanji (literal TEXT PRIMARY KEY, data TEXT NOT NULL);"
        )
        with gzip.open(DATA / "jmdict.jsonl.gz", "rt", encoding="utf-8") as lines:
            for line in lines:
                entry = json.loads(line)
                db.execute("INSERT INTO entries VALUES (?, ?)", (entry["id"], line))
                forms = {form[0] for form in entry["k"]} | {form[0] for form in entry["r"]}
                db.executemany("INSERT INTO forms VALUES (?, ?)", [(form, entry["id"]) for form in forms])
        with gzip.open(DATA / "kanjidic.jsonl.gz", "rt", encoding="utf-8") as lines:
            for line in lines:
                db.execute("INSERT OR IGNORE INTO kanji VALUES (?, ?)", (json.loads(line)["c"], line))
        db.execute("CREATE INDEX forms_form ON forms (form)")
        db.commit()
    finally:
        db.close()
    os.replace(partial, target)


def _candidates() -> list[Path]:
    name = f"dictionary-{_edition()}.sqlite"
    # Beside the data when that can be written (the image is built with it there), else a
    # temporary folder.
    return [DATA / name, Path(tempfile.gettempdir()) / f"mimic-japanese-{name}"]


def prepare() -> Path | None:
    """The SQLite file, built if it is not there yet. None when the data files are missing."""
    global _path
    if _path is not None:
        return _path
    with _lock:
        if _path is not None:
            return _path
        if not (DATA / "jmdict.jsonl.gz").exists():
            return None
        for candidate in _candidates():
            if candidate.exists():
                _path = candidate
                return _path
        for candidate in _candidates():
            try:
                _build(candidate)
            except OSError:
                continue
            _path = candidate
            logger.info("Japanese dictionary unpacked to %s", candidate)
            return _path
    return None


def _db() -> sqlite3.Connection | None:
    path = prepare()
    if path is None:
        return None
    db = getattr(_local, "db", None)
    if db is None or getattr(_local, "path", None) != path:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        _local.db, _local.path = db, path
    return db


_GRAMMAR = ("prt", "aux", "cop")


def _rank(entry: dict, word: str, by_kanji: bool) -> tuple:
    """Smaller is the likelier word for this spelling."""
    forms = entry["k"] if by_kanji else entry["r"]
    index, form = next((i, f) for i, f in enumerate(forms) if f[0] == word)
    # 49 marks a word from the lists of basic vocabulary that has no newspaper rank (する,
    # 君, 好き): such a word is as common as the best-ranked ones.
    score = BASIC_WORD if form[1] == 49 else form[1]
    if _SEARCH_ONLY & set(form[2]):
        score += 200
    elif _UNUSUAL & set(form[2]):
        score += 100
    first = entry["s"][0]
    if not by_kanji and form[1] < 99:
        kanji = [k for k in entry["k"] if not (_SEARCH_ONLY | _UNUSUAL) & set(k[2])]
        if not kanji and any(code.startswith(_GRAMMAR) for code in first["p"]):
            # は, が, を: asked for in kana, the particle comes before 歯 "tooth".
            score = -100
        elif not kanji or "uk" in first["m"]:
            score -= KANA_BONUS  # a word that is written in kana, asked for in kana
    # The dictionary's frequency marks come from newspapers, where する and 見る are not
    # marked as high as they should be: a word with many meanings is an everyday word.
    score -= min(len(entry["s"]), SENSE_CAP) * SENSE_WEIGHT
    return (score, index, entry["id"])


def _as_jisho(entry: dict, word: str, by_kanji: bool) -> dict:
    """The entry in the shape of one of Jisho's answers, which the dictionary code reads."""
    shown = lambda forms: [f for f in forms if not _SEARCH_ONLY & set(f[2])] or forms  # noqa: E731
    readings = shown(entry["r"])
    # A rare or outdated kanji spelling is not how the word is written (の is not 乃), unless
    # that spelling is the one asked for.
    kanji = [k for k in entry["k"] if not (_SEARCH_ONLY | _UNUSUAL) & set(k[2]) or (by_kanji and k[0] == word)]
    if by_kanji:
        written = word
        reading = next(
            (r[0] for r in readings if not (len(r) > 4 and r[4]) and (not r[3] or written in r[3])),
            readings[0][0],
        )
    else:
        reading = word if any(r[0] == word for r in readings) else readings[0][0]
        form = next(r for r in entry["r"] if r[0] == reading)
        allowed = [k[0] for k in kanji if not form[3] or k[0] in form[3]]
        written = None if (len(form) > 4 and form[4]) or not allowed else allowed[0]
    senses = []
    for sense in entry["s"]:
        # A sense can belong to only some of the spellings or readings.
        if (sense["k"] and written not in sense["k"] and word not in sense["k"]) or (
            sense["r"] and reading not in sense["r"] and word not in sense["r"]
        ):
            continue
        parts = []
        for code in sense["p"]:
            name = _part(code)
            if name and name not in parts:
                parts.append(name)
        senses.append(
            {
                "english_definitions": sense["g"],
                "parts_of_speech": parts,
                "tags": [_KANA_ALONE] if "uk" in sense["m"] else [],
            }
        )
    pair = {"reading": reading, **({"word": written} if written else {})}
    return {
        "slug": str(entry["id"]),
        "is_common": min(f[1] for f in entry["k"] + entry["r"]) < 99,
        "japanese": [pair, {"word": word} if by_kanji else {"reading": word}],
        "senses": senses,
    }


def search(word: str) -> dict | None:
    """Jisho-shaped answer for a word exactly as written, likeliest entry first. None when
    the word is not in the dictionary (or the dictionary is not there)."""
    db = _db()
    if db is None:
        return None
    wanted = unicodedata.normalize("NFKC", word).strip()
    rows = db.execute(
        "SELECT data FROM entries WHERE id IN (SELECT entry_id FROM forms WHERE form = ?)", (wanted,)
    ).fetchall()
    if not rows:
        return None
    found = []
    for (data,) in rows:
        entry = json.loads(data)
        by_kanji = any(k[0] == wanted for k in entry["k"])
        found.append((_rank(entry, wanted, by_kanji), entry, by_kanji))
    found.sort(key=lambda item: item[0])
    answers = [_as_jisho(entry, wanted, by_kanji) for _, entry, by_kanji in found[:MAX_ENTRIES]]
    answers = [answer for answer in answers if answer["senses"]]
    return {"data": answers} if answers else None


def kanji_in(text: str) -> list[dict]:
    """What KANJIDIC says of each kanji in ``text``, in the order they are written."""
    db = _db()
    if db is None:
        return []
    found, seen = [], set()
    for character in text:
        if character in seen or not ("\u3400" <= character <= "\u9fff" or "\uf900" <= character <= "\ufaff"):
            continue
        seen.add(character)
        row = db.execute("SELECT data FROM kanji WHERE literal = ?", (character,)).fetchone()
        if row:
            data = json.loads(row[0])
            found.append(
                {
                    "kanji": data["c"],
                    "meanings": data["m"][:4],
                    "on": data["on"][:3],
                    "kun": data["kun"][:3],
                    "grade": data["grade"],
                    "strokes": data["strokes"],
                    "frequency": data["freq"],
                }
            )
        if len(found) >= MAX_KANJI:
            break
    return found


if __name__ == "__main__":  # run while the image is built, so the first look-up does not wait
    print(prepare())
