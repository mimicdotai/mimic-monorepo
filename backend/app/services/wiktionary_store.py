"""Words answered from the server's own copy of Wiktionary (see wiktextract.py).

A language is loaded the first time a word of it is looked up: a process of its own reads
the language's file into the database (wiktionary_import.py), which takes from seconds to a
few minutes. Until it is done, Wiktionary itself is asked, as before; once it is, every word
of that language is answered here, and a word that is not in the copy is not in Wiktionary.
"""

import asyncio
import json
import logging
import sys
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.config import get_settings
from app.db.models import WiktionaryImport, WiktionaryWord
from app.db.session import async_session_factory
from app.services import wiktextract

logger = logging.getLogger(__name__)

# Japanese and Chinese have dictionaries of their own, and Korean words are found by asking
# Wiktionary which of several pages exist, which this copy does not answer.
NOT_KEPT = frozenset({"ja", "zh", "ko"})
CHECK_EVERY = 30.0  # seconds between looks at whether a language has finished loading
START_EVERY = 15 * 60.0  # and between attempts to start loading one
STUCK_AFTER = timedelta(hours=3)  # a loading that says "running" for this long has died
RETRY_FAILED_AFTER = timedelta(hours=6)

_ready: dict[str, bool] = {}
_checked: dict[str, float] = {}
_started: dict[str, float] = {}
_running: set[asyncio.Task] = set()


def _files(language: str) -> list[tuple[str, str]]:
    from app.services.dictionary import (
        WIKTIONARY_LANGUAGE_KEYS,
        WIKTIONARY_LANGUAGE_NAMES,
    )

    return list(
        zip(
            WIKTIONARY_LANGUAGE_KEYS.get(language, ()),
            WIKTIONARY_LANGUAGE_NAMES.get(language, ()),
            strict=True,
        )
    )


async def _status(codes: list[str]) -> dict[str, WiktionaryImport]:
    async with async_session_factory() as session:
        found = await session.scalars(
            select(WiktionaryImport).where(WiktionaryImport.language.in_(codes))
        )
        return {each.language: each for each in found}


async def _rows(codes: list[str], word: str) -> dict[str, str]:
    async with async_session_factory() as session:
        found = await session.execute(
            select(WiktionaryWord.language, WiktionaryWord.sections).where(
                WiktionaryWord.language.in_(codes), WiktionaryWord.word == word
            )
        )
        return {code: sections for code, sections in found}


def _should_start(status: WiktionaryImport | None, now: datetime) -> bool:
    if status is None:
        return True
    if status.status == "running":
        return now - status.started_at > STUCK_AFTER
    if status.status == "failed":
        return now - (status.finished_at or status.started_at) > RETRY_FAILED_AFTER
    return False


async def _start(language: str) -> None:
    """Load a language in a process of its own, so the server stays quick meanwhile."""
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "app.services.wiktionary_import", language
    )
    logger.info("Loading Wiktionary for %s (process %s)", language, process.pid)
    task = asyncio.create_task(process.wait())
    _running.add(task)
    task.add_done_callback(_running.discard)


async def is_ready(language: str) -> bool:
    """Whether the whole language is in the database; starts loading it when it is not."""
    if _ready.get(language):
        return True
    now = time.monotonic()
    if now - _checked.get(language, -CHECK_EVERY) < CHECK_EVERY:
        return False
    _checked[language] = now
    codes = [code for code, _ in _files(language)]
    status = await _status(codes)
    if codes and all(
        code in status and status[code].status == "done" for code in codes
    ):
        _ready[language] = True
        return True
    moment = datetime.now(UTC)
    if any(_should_start(status.get(code), moment) for code in codes) and (
        now - _started.get(language, -START_EVERY) >= START_EVERY
    ):
        _started[language] = now
        await _start(language)
    return False


async def page(title: str, language: str) -> tuple[bool, dict | None]:
    """(whether the copy answers for this language, the word's page or None when it has none).

    The page is in the shape Wiktionary's own service answers in. Anything going wrong
    here (no table yet, the database busy) leaves the word to Wiktionary."""
    if language in NOT_KEPT or not get_settings().local_wiktionary:
        return False, None
    files = _files(language)
    if not files:
        return False, None
    try:
        if not await is_ready(language):
            return False, None
        rows = await _rows([code for code, _ in files], title)
    except Exception:
        logger.warning(
            "The copy of Wiktionary could not be read for %s", language, exc_info=True
        )
        return False, None
    answer: dict = {}
    for code, name in files:
        if code in rows:
            answer.update(wiktextract.page(json.loads(rows[code]), code, name))
    return True, answer or None
