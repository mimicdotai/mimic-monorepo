from datetime import UTC, datetime, timedelta

from app.db.models import Flashcard
from app.services.flashcard_settings import FlashcardSettings
from app.services.flashcard_srs import Steps, apply_review, steps_from, use_steps

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _new_card() -> Flashcard:
    return Flashcard(
        srs_state="new", due_at=NOW, interval_seconds=None, interval_days=0.0, ease_factor=2.5,
        review_count=0, lapse_count=0, reps_completed=0, reps_total=5,
    )  # fmt: skip


def test_the_usual_steps_are_what_they_were() -> None:
    assert steps_from(FlashcardSettings()) == Steps(60, 360, 600, 4.0)


def test_a_learner_can_set_their_own_steps() -> None:
    use_steps(steps_from(FlashcardSettings(learning_again_minutes=2, learning_good_minutes=30, easy_interval_days=7)))
    try:
        assert apply_review(_new_card(), rating="again", now=NOW).due_at == NOW + timedelta(minutes=2)
        good = _new_card()
        assert apply_review(good, rating="good", now=NOW).due_at == NOW + timedelta(minutes=30)
        # Good again on the last step: the card leaves learning.
        assert apply_review(good, rating="good", now=NOW).srs_state == "review"
        easy = _new_card()
        apply_review(easy, rating="easy", now=NOW)
        assert easy.srs_state == "review" and easy.interval_days == 7.0
    finally:
        use_steps(Steps())


def test_good_is_never_shorter_than_again() -> None:
    steps = steps_from(FlashcardSettings(learning_again_minutes=20, learning_good_minutes=5))
    assert steps.again_seconds == steps.hard_seconds == steps.good_seconds == 1200
