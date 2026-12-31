"""How much of a song's vocabulary a learner already has cards for.

A song's words are its distinct lyric words that carry meaning: for Japanese the content
words the tokenizer finds (particles and endings left out), for other languages every word
of three letters or more. A word counts as known when the learner has a card for it, or has
marked it as known already.
"""

from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Flashcard, KnownWord
from app.services.lyric_tokens import SEGMENTED_LANGUAGES, tokenize_line
from app.services.word_types import word_key

MIN_WORD_LENGTH = 3


@lru_cache(maxsize=512)
def song_words(lyrics_body: str, language: str) -> frozenset[frozenset[str]]:
    """The song's words. Each word is the set of spellings a card for it could have.

    A Japanese word is known by the form it is sung in or by its dictionary form, so both
    count for the same word.
    """
    words: set[frozenset[str]] = set()
    if language in SEGMENTED_LANGUAGES:
        for line in lyrics_body.split("\n"):
            if not line.strip():
                continue
            for token in tokenize_line(line.strip(), language):
                if token.content:
                    words.add(frozenset({token.text, token.base}))
        return frozenset(words)
    for token in lyrics_body.split():
        key = word_key(token)
        if len(key) >= MIN_WORD_LENGTH and not key.isdigit():
            words.add(frozenset({key}))
    return frozenset(words)


def count_known(words: frozenset[frozenset[str]], card_words: set[str]) -> int:
    return sum(1 for spellings in words if not spellings.isdisjoint(card_words))


async def learner_card_words(session: AsyncSession, user_id, language: str) -> set[str]:
    """Every word the learner has a card for in this language, as written and lower-cased, and
    every word they marked as known already."""
    rows = await session.execute(
        select(Flashcard.front_word).where(
            Flashcard.user_id == user_id,
            Flashcard.language == language,
            Flashcard.selection_type == "word",
        )
    )
    known: set[str] = set()
    for (front_word,) in rows.all():
        text = (front_word or "").strip()
        if text:
            known.add(text)
            known.add(word_key(text))
    marked = await session.execute(
        select(KnownWord.word, KnownWord.base_form).where(
            KnownWord.user_id == user_id, KnownWord.language == language
        )
    )
    for word, base_form in marked.all():
        known.add(word)
        if base_form:
            known.add(base_form)
    return known
