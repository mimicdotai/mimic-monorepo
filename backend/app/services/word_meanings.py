"""Word meanings from the AI model, for words a free dictionary does not explain.

A dictionary entry can be missing (most conjugated Korean verbs), be only a pointer
("present tense form of 있다"), or belong to another word that is spelled alike. For those the
AI model is asked for the dictionary form and a short meaning. Answers for the dictionary
list are kept in the database, so each word is asked once.
"""

import logging
import re

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import WordMeaning
from app.services.openai_client import generate_word_entries

logger = logging.getLogger(__name__)

# Japanese and Chinese have full dictionaries of their own; the model is not asked for them.
DICTIONARY_LANGUAGES = frozenset({"ja", "zh"})
BATCH_SIZE = 40
MAX_WORD_LENGTH = 96

_asked: set[tuple[str, str]] = set()

_FORM_OF = re.compile(
    r"\b(form of|inflection of|plural of|singular of|participle of|tense of|conjugation of|"
    r"alternative spelling of|misspelling of|synonym of|abbreviation of|contraction of|"
    r"(present|past|future) tense|infinitive of)\b",
    re.IGNORECASE,
)


def ai_meanings_enabled(language: str) -> bool:
    settings = get_settings()
    return language not in DICTIONARY_LANGUAGES and (
        settings.ai_enabled_for("notes") or settings.ai_enabled_for("meanings")
    )


def is_form_pointer(meaning: str | None) -> bool:
    """Whether a dictionary "meaning" only points at another form ("plural of chat")."""
    return bool(meaning) and _FORM_OF.search(meaning.split(";", 1)[0]) is not None


def plausible_base(word: str, base: str | None) -> str | None:
    """The dictionary form the model gave, when it can be one of this word: it starts the same
    way and is not much longer. Anything else is left out rather than put on a card."""
    base = (base or "").strip()
    word = word.strip()
    if not base or not word or " " in base or base.casefold() == word.casefold():
        return None
    if base[0].casefold() != word[0].casefold() or len(base) > len(word) + 3:
        return None
    return base


async def stored_meanings(session: AsyncSession, language: str, words: list[str]) -> dict[str, WordMeaning]:
    if not words:
        return {}
    rows = await session.execute(
        select(WordMeaning).where(WordMeaning.language == language, WordMeaning.word.in_(words))
    )
    return {row.word: row for row in rows.scalars().all()}


async def fill_meanings(session: AsyncSession, language: str, words: list[str]) -> int:
    """Ask the model for the words that have no stored meaning yet. Returns how many were kept."""
    known = await stored_meanings(session, language, words)
    missing = [
        word
        for word in dict.fromkeys(words)
        # A meaning kept before word classes were asked for is asked once more, for its class.
        if (word not in known or known[word].kind is None)
        and len(word) <= MAX_WORD_LENGTH
        and (language, word) not in _asked
    ]
    kept = 0
    for start in range(0, len(missing), BATCH_SIZE):
        batch = missing[start : start + BATCH_SIZE]
        entries = await generate_word_entries(batch, language)
        if entries:
            # A word the model left out is one it does not know: not asked again until a restart.
            if len(_asked) >= 100000:
                _asked.clear()
            _asked.update((language, word) for word in batch)
        rows = [
            {
                "language": language,
                "word": word,
                "base": plausible_base(word, entry["base"]),
                "meaning": entry["meaning"][:200],
                "kind": entry.get("kind") or None,
            }
            for word, entry in entries.items()
        ]
        if not rows:
            continue
        statement = insert(WordMeaning).values(rows)
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=["language", "word"],
                set_={
                    "base": statement.excluded.base,
                    "meaning": statement.excluded.meaning,
                    "kind": statement.excluded.kind,
                },
            )
        )
        await session.commit()
        kept += len(rows)
    if kept:
        logger.info("Kept %d word meanings from the model (%s)", kept, language)
    return kept
