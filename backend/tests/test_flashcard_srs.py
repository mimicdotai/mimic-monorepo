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
    assert (card.srs_state, card.interval_seconds) == ("learning", 60)


def test_intervals_grow_until_the_card_is_completed() -> None:
    card = _card()
    apply_review(card, rating="easy", now=NOW)
    assert (card.srs_state, card.interval_days) == ("review", 4.0)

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


def test_streak_counts_back_from_today_and_forgives_an_unfinished_today() -> None:
    from datetime import date

    from app.services.flashcard_srs import streak_from_days

    today = date(2026, 3, 10)
    assert streak_from_days(set(), today) == 0
    assert streak_from_days({date(2026, 3, 10), date(2026, 3, 9), date(2026, 3, 8)}, today) == 3
    # Nothing reviewed yet today: yesterday's run still stands.
    assert streak_from_days({date(2026, 3, 9), date(2026, 3, 8)}, today) == 2
    # Two missed days in a row end it (one alone is forgiven, see the freeze test).
    assert streak_from_days({date(2026, 3, 7), date(2026, 3, 6)}, today) == 0


def test_longest_streak_finds_the_best_run() -> None:
    from datetime import date

    from app.services.flashcard_srs import longest_streak

    days = {date(2026, 3, d) for d in (1, 2, 3, 7, 8, 20)}
    assert longest_streak(days) == 3
    assert longest_streak(set()) == 0


def test_one_missed_day_a_week_is_forgiven() -> None:
    from datetime import date

    from app.services.flashcard_srs import summarize_streak

    def d(day: int) -> date:
        return date(2026, 3, day)

    # Reviewed 1-3, missed 4, reviewed 5-6: the streak carries on and counts reviewed days.
    summary = summarize_streak({d(1), d(2), d(3), d(5), d(6)}, d(6))
    assert (summary.current, summary.longest, summary.last_freeze_day) == (5, 5, d(4))
    assert not summary.freeze_available

    # A second miss in the same week is not forgiven.
    summary = summarize_streak({d(1), d(2), d(4), d(6), d(7)}, d(7))
    assert summary.current == 2

    # Missed yesterday, not reviewed yet today: still alive thanks to the freeze.
    summary = summarize_streak({d(1), d(2), d(3)}, d(5))
    assert summary.current == 3 and summary.last_freeze_day == d(4)

    # More than a week later the freeze is back.
    days = {d(1), d(2), d(4)} | {d(n) for n in range(5, 13)} | {d(14)}
    assert summarize_streak(days, d(14)).current == 12


def test_cards_rated_again_stay_in_todays_queue() -> None:
    from app.services.flashcard_srs import _is_ready, _queue_order

    again = _card()
    apply_review(again, rating="again", now=NOW)  # due in one minute
    assert again.srs_state == "learning"
    assert _is_ready(again, NOW)

    tomorrow = _card()
    apply_review(tomorrow, rating="easy", now=NOW)  # due in days
    assert not _is_ready(tomorrow, NOW)

    # A card waiting out its minute comes after cards that are due right now.
    fresh = _card()
    fresh.created_at = again.created_at = NOW
    assert sorted([again, fresh], key=_queue_order(NOW)) == [fresh, again]


def test_a_card_always_rated_good_comes_back_further_and_further_apart() -> None:
    card = _card()
    apply_review(card, rating="good", now=NOW)
    apply_review(card, rating="good", now=NOW)
    intervals = [card.interval_days]
    for _ in range(5):
        apply_review(card, rating="good", now=NOW)
        intervals.append(card.interval_days)
    assert intervals == [1.0, 3.0, 8.0, 20.0, 50.0, 125.0]  # the ease of 2.5 each time


def test_each_answer_gives_a_longer_wait_than_the_one_below_it() -> None:
    waits = []
    for rating in ("hard", "good", "easy"):
        card = _card()
        card.srs_state, card.interval_days = "review", 1.0
        apply_review(card, rating=rating, now=NOW)
        waits.append(card.interval_days)
    assert waits == [2.0, 3.0, 4.0]


def test_a_card_comes_back_at_the_start_of_its_day_not_at_the_same_hour() -> None:
    late = datetime(2026, 1, 1, 22, 30, tzinfo=UTC)
    card = _card()
    apply_review(card, rating="good", now=late)
    apply_review(card, rating="good", now=late)
    assert card.due_at == datetime(2026, 1, 2, tzinfo=UTC)


def test_the_rating_buttons_show_what_each_answer_would_do_to_this_card() -> None:
    from app.services.flashcard_srs import preview_labels

    card = _card()
    assert preview_labels(card, now=NOW) == {"again": "<1min", "hard": "<6min", "good": "<10min", "easy": "4d"}
    card.srs_state, card.interval_days = "review", 8.0
    assert preview_labels(card, now=NOW) == {"again": "<1min", "hard": "10d", "good": "20d", "easy": "26d"}
    assert (card.srs_state, card.interval_days) == ("review", 8.0)  # only a preview


def test_good_on_a_card_that_came_back_sends_it_to_tomorrow() -> None:
    from app.services.flashcard_srs import preview_labels

    card = _card()
    apply_review(card, rating="again", now=NOW)
    assert card.srs_state == "learning"
    assert preview_labels(card, now=NOW)["good"] == "1d"
    apply_review(card, rating="good", now=NOW)
    assert (card.srs_state, card.interval_days) == ("review", 1.0)


def test_hard_on_a_card_that_came_back_keeps_it_in_the_session() -> None:
    card = _card()
    apply_review(card, rating="again", now=NOW)
    apply_review(card, rating="hard", now=NOW)
    assert card.srs_state == "learning"
