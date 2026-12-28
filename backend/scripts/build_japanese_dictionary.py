"""Turn the published JMdict and KANJIDIC files into the compact files the server carries.

    python scripts/build_japanese_dictionary.py JMdict_e.gz kanjidic2.xml.gz

Both come from the Electronic Dictionary Research and Development Group
(https://www.edrdg.org/pub/Nihongo/), under CC BY-SA 4.0. Run this again to take in a newer
edition; the results are app/data/japanese/jmdict.jsonl.gz and kanjidic.jsonl.gz.
"""

import gzip
import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree

OUT = Path(__file__).resolve().parent.parent / "app" / "data" / "japanese"
_ENTITY = re.compile(r'<!ENTITY (\S+) "([^"]*)">')


def _priority(tags: list[str]) -> int:
    """How common a spelling is: 1 (the commonest two thousand words) to 48, 49 for a common
    word without a rank, 99 for the rest."""
    ranks = [int(tag[2:]) for tag in tags if tag.startswith("nf")]
    if ranks:
        return min(ranks)
    return 49 if any(tag in {"news1", "ichi1", "spec1", "spec2", "gai1"} for tag in tags) else 99


def jmdict(source: Path) -> tuple[str, int]:
    with gzip.open(source, "rt", encoding="utf-8") as handle:
        head = handle.read(200_000)
    # "&uk;" stands for "word usually written using kana alone": keep the short codes.
    codes = {text: code for code, text in _ENTITY.findall(head)}
    created = re.search(r"JMdict created: (\S+)", head)
    count = 0
    with gzip.open(source, "rb") as raw, gzip.open(OUT / "jmdict.jsonl.gz", "wt", encoding="utf-8") as out:
        for _, element in ElementTree.iterparse(raw):
            if element.tag != "entry":
                continue
            code = lambda node: codes.get(node.text or "", node.text or "")  # noqa: E731
            kanji = [
                [k.findtext("keb"), _priority([p.text for p in k.findall("ke_pri")]), [code(i) for i in k.findall("ke_inf")]]
                for k in element.findall("k_ele")
            ]
            readings = [
                [
                    r.findtext("reb"),
                    _priority([p.text for p in r.findall("re_pri")]),
                    [code(i) for i in r.findall("re_inf")],
                    [x.text for x in r.findall("re_restr")],
                    r.find("re_nokanji") is not None,
                ]
                for r in element.findall("r_ele")
            ]
            senses, parts = [], []
            for sense in element.findall("sense"):
                # A sense without parts of speech has those of the sense before it.
                parts = [code(p) for p in sense.findall("pos")] or parts
                glosses = [g.text for g in sense.findall("gloss") if g.text]
                if not glosses:
                    continue
                senses.append(
                    {
                        "p": parts,
                        "m": [code(m) for m in sense.findall("misc")],
                        "g": glosses,
                        "k": [x.text for x in sense.findall("stagk")],
                        "r": [x.text for x in sense.findall("stagr")],
                    }
                )
            if readings and senses:
                row = {"id": int(element.findtext("ent_seq")), "k": kanji, "r": readings, "s": senses}
                out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
                count += 1
            element.clear()
    return (created.group(1) if created else "unknown"), count


def kanjidic(source: Path) -> int:
    count = 0
    with gzip.open(source, "rb") as raw, gzip.open(OUT / "kanjidic.jsonl.gz", "wt", encoding="utf-8") as out:
        for _, element in ElementTree.iterparse(raw):
            if element.tag != "character":
                continue
            number = lambda path: int(text) if (text := element.findtext(path)) else None  # noqa: E731
            row = {
                "c": element.findtext("literal"),
                "m": [m.text for m in element.iter("meaning") if m.text and not m.get("m_lang")],
                "on": [r.text for r in element.iter("reading") if r.get("r_type") == "ja_on"],
                "kun": [r.text for r in element.iter("reading") if r.get("r_type") == "ja_kun"],
                "grade": number("misc/grade"),
                "strokes": number("misc/stroke_count"),
                "freq": number("misc/freq"),
            }
            out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            count += 1
            element.clear()
    return count


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    edition, words = jmdict(Path(sys.argv[1]))
    characters = kanjidic(Path(sys.argv[2]))
    (OUT / "EDITION").write_text(f"{edition}\n")
    print(f"JMdict {edition}: {words} entries; KANJIDIC: {characters} kanji")
