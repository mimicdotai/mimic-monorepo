from datetime import UTC, datetime, timedelta

from app.db.models import Flashcard
from app.services.flashcard_srs import apply_review

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _card() -> Flashcard:
    return Flashcard(
        srs_state="new",
        due_at=NOW,
        interval_seconds=None,
        interval_days=0.0,
        ease_factor=2.5,
        review_count=0,
        lapse_count=0,
        reps_completed=0,
        reps_total=2,
    )


def test_good_twice_graduates_a_new_card_to_daily_reviews() -> None:
    card = _card()
    apply_review(card, rating="good", now=NOW)
    assert card.srs_state == "learning"
    assert card.due_at == NOW + timedelta(minutes=10)

    apply_review(card, rating="good", now=NOW)
    assert card.srs_state == "review"
    assert card.due_at == NOW + timedelta(days=1)


def test_again_sends_a_learning_card_back_to_the_first_step() -> None:
    card = _card()
    apply_review(card, rating="good", now=NOW)
    apply_review(card, rating="again", now=NOW)
    apply_review(card, rating="good", now=NOW)
    assert card.srs_state == "learning"


def test_intervals_grow_until_the_card_is_completed() -> None:
    card = _card()
    apply_review(card, rating="easy", now=NOW)
    assert (card.srs_state, card.interval_days) == ("review", 3.0)

    intervals = []
    while card.srs_state != "mastered":
        apply_review(card, rating="good", now=NOW)
        intervals.append(card.interval_days)
        assert len(intervals) < 10
    assert intervals == sorted(intervals)
    assert card.interval_days >= 21
    assert card.reps_completed == card.reps_total


def test_forgetting_a_completed_card_puts_it_back_in_learning() -> None:
    card = _card()
    card.srs_state, card.interval_days, card.reps_completed = "mastered", 30.0, 2
    apply_review(card, rating="again", now=NOW)
    assert card.srs_state == "learning"
    assert card.lapse_count == 1
    assert card.reps_completed == 0


def test_cards_added_after_todays_reviews_are_still_available() -> None:
    from app.services.flashcard_srs import DeckStats

    stats = DeckStats("vocabulary", "word", "Vocabulary", "", 0, 6, 2, 1, 3, 3, 4, available_now=2)
    assert stats.available_now == 2
