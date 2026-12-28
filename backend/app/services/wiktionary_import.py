"""Load one language's Wiktextract file into the database.

    python -m app.services.wiktionary_import es

Run as a process of its own (wiktionary_store starts it), so reading a file of a gigabyte
does not slow the server down. The file is read as it arrives and never held whole: each
line becomes a small row in a working table, and at the end the rows of a word are joined
and swapped in for the language in one step. Until then the old words, or Wiktionary itself,
keep answering.
"""

import asyncio
import json
import logging
import os
import sys
import zlib
from datetime import UTC, datetime
from urllib.parse import quote

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from app.config import get_settings
from app.services.dictionary import WIKTIONARY_LANGUAGE_KEYS, WIKTIONARY_LANGUAGE_NAMES
from app.services.wiktextract import compact

logger = logging.getLogger(__name__)

SOURCE = "https://kaikki.org/dictionary/{folder}/kaikki.org-dictionary-{name}.jsonl.gz"
BATCH = 5000
# One loading at a time for the whole database, whichever server process starts it.
LOCK = 7_431_902


def source_url(language_name: str) -> str:
    """Where Wiktextract publishes a language: "Norwegian Bokmål" is in the folder of that
    name, in a file named without the space."""
    return SOURCE.format(
        folder=quote(language_name), name=quote(language_name.replace(" ", ""))
    )


def files_of(language: str) -> list[tuple[str, str]]:
    """(Wiktionary's code, its name) of each file a language of the app is made of."""
    return list(
        zip(
            WIKTIONARY_LANGUAGE_KEYS[language],
            WIKTIONARY_LANGUAGE_NAMES[language],
            strict=True,
        )
    )


async def _lines(response: httpx.Response):
    """The lines of a gzipped file as it downloads."""
    unzip = zlib.decompressobj(wbits=31)
    rest = b""
    async for chunk in response.aiter_bytes(1 << 16):
        rest += unzip.decompress(chunk)
        *lines, rest = rest.split(b"\n")
        for line in lines:
            yield line
    rest += unzip.flush()
    if rest.strip():
        yield rest


async def _copy(connection: AsyncConnection, rows: list[tuple]) -> None:
    raw = await connection.get_raw_connection()
    await raw.driver_connection.copy_records_to_table(
        "wiktionary_staging",
        records=rows,
        columns=("language", "word", "seq", "section"),
    )


async def load_file(
    connection: AsyncConnection, code: str, name: str, lines=None
) -> int:
    """Load one file; returns the number of words. ``lines`` stands in for the download."""
    started = datetime.now(UTC)
    await connection.execute(
        text(
            "INSERT INTO wiktionary_imports (language, status, words, started_at) VALUES (:code, 'running', 0, :now) "
            "ON CONFLICT (language) DO UPDATE SET status = 'running', started_at = :now, error = NULL"
        ),
        {"code": code, "now": started},
    )
    await connection.execute(
        text("TRUNCATE wiktionary_staging")
    )  # one loading at a time: all of it is ours
    await connection.commit()

    edition = None
    seq = 0
    rows: list[tuple] = []

    async def take(stream) -> None:
        nonlocal seq, rows
        async for line in stream:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            kept = (
                compact(entry)
                if isinstance(entry, dict) and entry.get("lang_code") == code
                else None
            )
            if kept is None:
                continue
            seq += 1
            rows.append(
                (
                    code,
                    entry["word"],
                    seq,
                    json.dumps(kept, ensure_ascii=False, separators=(",", ":")),
                )
            )
            if len(rows) >= BATCH:
                await _copy(connection, rows)
                await connection.commit()
                rows = []

    if lines is not None:
        await take(lines)
    else:
        headers = {"User-Agent": "MimicLyrics/1.0 (dictionary import)"}
        async with (
            httpx.AsyncClient(timeout=httpx.Timeout(60, read=300), follow_redirects=True) as client,
            client.stream("GET", source_url(name), headers=headers) as response,
        ):
            response.raise_for_status()
            edition = response.headers.get("last-modified")
            await take(_lines(response))
    if rows:
        await _copy(connection, rows)
    if seq == 0:
        raise RuntimeError(f"No entries for {code} in the file")

    # The swap: the language's old words go and the new ones come in one step.
    await connection.execute(
        text("DELETE FROM wiktionary_words WHERE language = :code"), {"code": code}
    )
    await connection.execute(
        text(
            "INSERT INTO wiktionary_words (language, word, sections) "
            "SELECT language, word, '[' || string_agg(section, ',' ORDER BY seq) || ']' "
            "FROM wiktionary_staging WHERE language = :code GROUP BY language, word"
        ),
        {"code": code},
    )
    words = await connection.scalar(
        text("SELECT count(*) FROM wiktionary_words WHERE language = :code"),
        {"code": code},
    )
    await connection.execute(text("TRUNCATE wiktionary_staging"))
    await connection.execute(
        text(
            "UPDATE wiktionary_imports SET status = 'done', words = :words, edition = :edition, "
            "finished_at = :now WHERE language = :code"
        ),
        {"code": code, "words": words, "edition": edition, "now": datetime.now(UTC)},
    )
    await connection.commit()
    return int(words or 0)


async def load_language(language: str) -> None:
    engine = create_async_engine(get_settings().database_url)
    try:
        async with engine.connect() as connection:
            if not await connection.scalar(
                text("SELECT pg_try_advisory_lock(:lock)"), {"lock": LOCK}
            ):
                logger.info(
                    "Another Wiktionary loading is running; %s waits its turn", language
                )
                return
            for code, name in files_of(language):
                done = await connection.scalar(
                    text(
                        "SELECT status = 'done' FROM wiktionary_imports WHERE language = :code"
                    ),
                    {"code": code},
                )
                if done and "--again" not in sys.argv:
                    continue
                try:
                    words = await load_file(connection, code, name)
                    logger.info(
                        "Wiktionary %s (%s): %d words loaded", name, code, words
                    )
                except Exception as error:
                    await connection.rollback()
                    await connection.execute(
                        text(
                            "UPDATE wiktionary_imports SET status = 'failed', error = :error, finished_at = :now "
                            "WHERE language = :code"
                        ),
                        {
                            "code": code,
                            "error": repr(error)[:500],
                            "now": datetime.now(UTC),
                        },
                    )
                    await connection.execute(text("TRUNCATE wiktionary_staging"))
                    await connection.commit()
                    logger.exception("Loading Wiktionary %s (%s) failed", name, code)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        os.nice(10)  # the server answering learners comes first
    except OSError:
        pass
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    if wanted not in WIKTIONARY_LANGUAGE_KEYS:
        sys.exit(f"Unknown language: {wanted!r}")
    asyncio.run(load_language(wanted))
