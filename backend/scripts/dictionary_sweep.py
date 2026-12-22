"""Run a list of common words through the dictionaries and say which meanings look wrong.

Every word is looked up the way a card's word is (Jisho for Japanese, CC-CEDICT for Chinese,
Wiktionary for the rest) and its meaning is put through ``app.services.meaning_checks``. The
result is a table of what a card would show for each word and what looks wrong with it.

    uv run python scripts/dictionary_sweep.py --language fr --words fr.txt --report fr.tsv

``--words`` is a file with one word per line, most common first. One way to make it:

    uv run --with wordfreq python -c "from wordfreq import top_n_list; print('\\n'.join(top_n_list('fr', 500)))"

Answers are kept in ``--cache``, so a second run (after a fix to the dictionary code) asks
the dictionaries nothing and shows at once what the fix changed; ``--offline`` makes sure of
it. The dictionaries are free services with limits: the sweep waits as long as they ask when
they say "too many requests".
"""

import argparse
import asyncio
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services import dictionary, meaning_checks  # noqa: E402

REQUEST_TIMEOUT_SECONDS = 20.0
# How often one address is asked again after "too many requests" or a failure, and how long
# to wait when the answer does not say.
MAX_TRIES = 6
DEFAULT_WAIT_SECONDS = 30.0
LONGEST_WAIT_SECONDS = 300.0
BUSY = (429, 500, 502, 503, 504)


class RememberingClient(httpx.AsyncClient):
    """Asks each address once: the answer is kept in a folder and given back from there.

    Requests go out one at a time with a pause between them, and a busy service is waited for.
    """

    def __init__(
        self, cache: Path | None, spacing: float, user_agent: str | None, offline: bool = False
    ) -> None:
        super().__init__(timeout=REQUEST_TIMEOUT_SECONDS)
        self._cache = cache
        self._spacing = spacing
        self._user_agent = user_agent
        self._offline = offline
        self._turn = asyncio.Lock()
        self.asked = 0
        if cache is not None:
            cache.mkdir(parents=True, exist_ok=True)

    def _kept(self, address: str) -> Path | None:
        if self._cache is None:
            return None
        return self._cache / f"{hashlib.sha256(address.encode()).hexdigest()}.json"

    async def get(self, url, *, params=None, headers=None, **rest):  # type: ignore[override]
        request = self.build_request("GET", url, params=params)
        address = str(request.url)
        kept = self._kept(address)
        if kept is not None and kept.exists():
            saved = json.loads(kept.read_text(encoding="utf-8"))
            return httpx.Response(saved["status"], text=saved["text"], request=request)
        if self._offline:
            raise httpx.RequestError("not kept, and the sweep is offline", request=request)
        if self._user_agent:
            headers = {**(headers or {}), "User-Agent": self._user_agent}
        async with self._turn:
            for attempt in range(1, MAX_TRIES + 1):
                await asyncio.sleep(self._spacing)
                self.asked += 1
                try:
                    response = await super().get(url, params=params, headers=headers, **rest)
                except httpx.HTTPError:
                    if attempt == MAX_TRIES:
                        raise
                    await asyncio.sleep(DEFAULT_WAIT_SECONDS)
                    continue
                if response.status_code not in BUSY:
                    break
                if attempt == MAX_TRIES:
                    # Never taken for "no such word": the word is listed as not checked.
                    response.raise_for_status()
                # The service says how long to stay away; it is taken at its word.
                await asyncio.sleep(_wait_asked_for(response))
        if kept is not None and response.status_code in (200, 404):
            kept.write_text(
                json.dumps({"status": response.status_code, "text": response.text}), encoding="utf-8"
            )
        return response


def _wait_asked_for(response: httpx.Response) -> float:
    try:
        asked = float(response.headers.get("retry-after", ""))
    except ValueError:
        asked = DEFAULT_WAIT_SECONDS
    return min(max(asked, 1.0), LONGEST_WAIT_SECONDS) + 1.0


def read_words(path: Path, limit: int) -> list[str]:
    words: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        word = line.strip()
        if word and not word.startswith("#") and word not in words:
            words.append(word)
        if len(words) >= limit:
            break
    return words


async def look_up(client: httpx.AsyncClient, word: str, language: str) -> dictionary.WordEntry | None:
    """The entry a card for this word would be made from."""
    if language == "ja":
        # A sung form is looked up by its dictionary form first, and of words written the
        # same the one of its kind is taken, as cards do.
        from app.services.lyric_tokens import japanese_word_kind, tokenize_japanese_line

        tokens = tokenize_japanese_line(word)
        base = tokens[0].base if len(tokens) == 1 and tokens[0].base != word else None
        kind = japanese_word_kind(word)
        if base:
            entry = await dictionary.lookup_entry(client, base, language)
            if entry is not None:
                return dictionary.entry_for_kind(entry, kind)
        return dictionary.entry_for_kind(await dictionary.lookup_entry(client, word, language), kind)
    return await dictionary.lookup_entry(client, word, language)


async def sweep(args: argparse.Namespace) -> int:
    words = read_words(Path(args.words), args.limit)
    rows: list[dict[str, str]] = []
    counts: Counter[str] = Counter()
    flagged = unchecked = 0
    async with RememberingClient(
        Path(args.cache) if args.cache else None, args.spacing, args.user_agent, args.offline
    ) as client:
        for rank, word in enumerate(words, start=1):
            try:
                entry = await look_up(client, word, args.language)
            except (httpx.HTTPError, ValueError) as exc:
                unchecked += 1
                rows.append({"rank": str(rank), "word": word, "problems": f"not checked: {exc!r}"[:200]})
                continue
            found = meaning_checks.entry_problems(word, args.language, entry)
            flagged += bool(found)
            counts.update(found)
            rows.append(
                {
                    "rank": str(rank),
                    "word": word,
                    "meaning": meaning_checks.card_meaning(entry),
                    "problems": ", ".join(found),
                    "full": entry.meaning if entry else "",
                    "form": (entry.dictionary_form or "") if entry else "",
                    # A meaning checked by hand (app/services/word_overrides.py) leads the entry.
                    "by_hand": "yes" if entry and entry.source == dictionary.CHECKED_BY_HAND else "",
                    # Other words written the same, which the line a word is sung in chooses from.
                    "others": " | ".join(other.first_sense for other in entry.alternatives) if entry else "",
                }
            )
        asked = client.asked
    if args.report:
        report = Path(args.report)
        report.parent.mkdir(parents=True, exist_ok=True)
        with report.open("w", encoding="utf-8", newline="") as handle:
            columns = ["rank", "word", "meaning", "problems", "full", "form", "by_hand", "others"]
            writer = csv.DictWriter(handle, fieldnames=columns, delimiter="\t", restval="")
            writer.writeheader()
            writer.writerows(rows)
    shown = 0
    for row in rows:
        if row["problems"] and shown < args.show:
            shown += 1
            print(f"{row['rank']:>4}  {row['word']}  ->  {row['meaning'] or '-'}   [{row['problems']}]")
    summary = ", ".join(f"{name} {count}" for name, count in counts.most_common()) or "nothing"
    not_checked = f", {unchecked} not checked" if unchecked else ""
    print(f"{args.language}: {len(words)} words, {flagged} flagged ({summary}){not_checked} [{asked} requests]")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--language", required=True, help="the language code the app uses (fr, ja, zh, ...)")
    parser.add_argument("--words", required=True, help="a file with one word per line, most common first")
    parser.add_argument("--limit", type=int, default=500, help="how many words to check")
    parser.add_argument("--cache", default="", help="a folder to keep the dictionaries' answers in")
    parser.add_argument("--report", default="", help="write the whole table to this .tsv file")
    parser.add_argument("--spacing", type=float, default=0.5, help="seconds between two requests")
    parser.add_argument("--user-agent", default="", help="sent instead of the app's own, when given")
    parser.add_argument("--show", type=int, default=40, help="how many flagged words to print")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="ask the dictionaries nothing: only kept answers are used (to see what a code change does)",
    )
    return asyncio.run(sweep(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
