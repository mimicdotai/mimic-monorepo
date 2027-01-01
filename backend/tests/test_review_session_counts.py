"""The review session says how the deck stands, so the line above the first card is filled."""

import asyncio
import uuid
from types import SimpleNamespace

from app.routers import flashcards as routes


def test_the_session_carries_the_new_learning_and_review_counts(monkeypatch):
    stats = SimpleNamespace(
        label="Vocabulary",
        due_today=7,
        reviewed_today=2,
        available_now=5,
        new=4,
        learning=1,
        review=2,
    )

    async def deck_stats(*_args, **_kwargs):
        return stats

    async def review_queue(*_args, **_kwargs):
        return []

    monkeypatch.setattr(routes, "get_deck_stats", deck_stats)
    monkeypatch.setattr(routes, "get_review_queue", review_queue)
    user = SimpleNamespace(id=uuid.uuid4(), preferred_language="es")

    answer = asyncio.run(
        routes.get_review_session(user, SimpleNamespace(), "word", "es", None, None)
    )

    assert (answer.new, answer.learning, answer.review) == (4, 1, 2)
    assert (answer.due_today, answer.reviewed_today, answer.remaining_today) == (
        7,
        2,
        5,
    )
    assert answer.queue == []
