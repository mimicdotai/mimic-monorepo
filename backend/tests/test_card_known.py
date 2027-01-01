""" "I know it" on a card: out of reviews, nothing else on the card changed."""

import asyncio
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.config import get_settings
from app.db.models import Flashcard
from app.routers import flashcards as routes


class OneCardSession:
    """Stands in for the database: holds the one card the learner owns, or none."""

    def __init__(self, card):
        self.card = card
        self.commits = 0

    async def scalar(self, statement):
        # Only the card asked for, and only for the learner it belongs to.
        asked = set(statement.compile().params.values())
        if self.card is None or not {self.card.id, self.card.user_id} <= asked:
            return None
        return self.card

    async def commit(self):
        self.commits += 1

    async def refresh(self, _card):
        return None


USER = SimpleNamespace(id=uuid.uuid4())


def _card(**changes) -> Flashcard:
    now = datetime(2026, 12, 31, tzinfo=UTC)
    card = Flashcard(
        id=uuid.uuid4(),
        user_id=USER.id,
        spotify_track_id="track",
        selection_type="word",
        front_word="soldo",
        reading=None,
        meaning="penny",
        example_lyric="A line that was sung",
        example_translation="What the line says",
        notes=None,
        language="it",
        is_suspended=False,
        reps_completed=0,
        reps_total=2,
        srs_state="review",
        due_at=now,
        interval_days=4.0,
        ease_factor=2.5,
        review_count=3,
        lapse_count=0,
        created_at=now,
        updated_at=now,
    )
    for name, value in changes.items():
        setattr(card, name, value)
    return card


def _set_known(card, known: bool, *, user=USER, asked=None) -> OneCardSession:
    session = OneCardSession(card)
    card_id = asked or (card.id if card is not None else uuid.uuid4())
    asyncio.run(
        routes.set_flashcard_known(
            card_id, routes.CardKnownRequest(known=known), user, session
        )
    )
    return session


def test_a_card_marked_as_known_leaves_the_reviews_and_keeps_its_schedule():
    card = _card()
    session = _set_known(card, True)
    assert card.is_suspended is True
    assert session.commits == 1
    # The schedule is as it was, so the card picks up where it stopped when it comes back.
    assert (card.srs_state, card.interval_days, card.review_count) == ("review", 4.0, 3)
    assert (card.front_word, card.meaning, card.example_translation) == (
        "soldo",
        "penny",
        "What the line says",
    )


def test_the_same_call_brings_the_card_back():
    card = _card(is_suspended=True)
    _set_known(card, False)
    assert card.is_suspended is False


def test_known_is_what_the_call_means_when_nothing_is_said():
    assert routes.CardKnownRequest().known is True


def test_a_card_that_does_not_exist_is_not_found():
    with pytest.raises(HTTPException) as refused:
        _set_known(None, True)
    assert refused.value.status_code == 404


def test_another_learners_card_is_not_found_and_not_changed():
    card = _card()
    with pytest.raises(HTTPException) as refused:
        _set_known(card, True, user=SimpleNamespace(id=uuid.uuid4()))
    assert refused.value.status_code == 404
    assert card.is_suspended is False


def _edit(card, monkeypatch, *, translation_allowed: bool):
    monkeypatch.setattr(get_settings(), "lyric_translation", translation_allowed)
    body = routes.UpdateFlashcardRequest(
        selection_type="word",
        front_word="soldo",
        meaning="penny, cent",
        example_lyric="A line that was sung",
        # What the app holds for the card: nothing, when it was sent no translated line.
        example_translation="" if not translation_allowed else "A better translation",
    )
    asyncio.run(routes.update_flashcard(card.id, body, USER, OneCardSession(card)))


def test_editing_a_card_keeps_its_translated_line_while_translation_is_off(monkeypatch):
    card = _card()
    _edit(card, monkeypatch, translation_allowed=False)
    assert card.meaning == "penny, cent"
    assert card.example_translation == "What the line says"


def test_editing_a_card_changes_its_translated_line_when_translation_is_allowed(
    monkeypatch,
):
    card = _card()
    _edit(card, monkeypatch, translation_allowed=True)
    assert card.example_translation == "A better translation"
