"""Older word cards are retitled with the dictionary form of their word.

Cards made before the server took particles and case endings off (낭만을, evde) still carry
the word as it was sung. Each start, those cards are looked up once more and renamed. Only a
title that still stands in the card's own lyric line is touched, so a title the user typed
themselves is left alone.
"""

import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.flashcard import Flashcard
from app.services.dictionary_forms import BASE_FORM_LANGUAGES, base_forms

logger = logging.getLogger(__name__)

# Cards made after this already get their dictionary form when they are made.
MADE_BEFORE = datetime(2027, 1, 15, tzinfo=UTC)
BATCH_SIZE = 40
_PUNCTUATION = ".,;:!?…\"'“”‘’()[]~-、。！？"


def sung_as_titled(card: Flashcard) -> bool:
    """Whether the title is one word standing in the card's lyric line as it is."""
    title = card.front_word.strip()
    sung = [word.strip(_PUNCTUATION) for word in card.example_lyric.split()]
    return bool(title) and " " not in title and title in sung


async def retitle_old_cards(session: AsyncSession) -> int:
    """Rename older word cards to their dictionary form. Returns how many were renamed."""
    rows = await session.execute(
        select(Flashcard).where(
            Flashcard.selection_type == "word",
            Flashcard.language.in_(BASE_FORM_LANGUAGES),
            Flashcard.created_at < MADE_BEFORE,
        )
    )
    cards = [card for card in rows.scalars().all() if sung_as_titled(card)]
    renamed = 0
    for language in sorted({card.language for card in cards}):
        in_language = [card for card in cards if card.language == language]
        for start in range(0, len(in_language), BATCH_SIZE):
            batch = in_language[start : start + BATCH_SIZE]
            bases = await base_forms([card.front_word.strip() for card in batch], language)
            for card in batch:
                base = bases.get(card.front_word.strip())
                if base and base != card.front_word.strip():
                    card.front_word = base
                    renamed += 1
    if renamed:
        await session.commit()
        logger.info("Retitled %d older cards with their dictionary form", renamed)
    return renamed
