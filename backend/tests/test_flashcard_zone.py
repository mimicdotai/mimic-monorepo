from datetime import UTC, date, datetime, timedelta

import pytest

from app.db.models import Flashcard
from app.services.flashcard_srs import (
    apply_review,
    local_day,
    start_of_day,
    use_zone,
    utc_day_bounds,
    zone_from,
)


@pytest.fixture(autouse=True)
def _back_to_utc():
    yield
    use_zone(UTC)


def test_the_day_turns_at_the_learners_own_midnight() -> None:
    # 23:30 in Oslo on 10 January is 22:30 UTC; 00:30 in Tokyo on the 11th is 15:30 UTC the 10th.
    moment = datetime(2026, 1, 10, 22, 30, tzinfo=UTC)
    use_zone(zone_from("Europe/Oslo", None))
    assert local_day(moment) == date(2026, 1, 10)
    assert utc_day_bounds(moment) == (
        datetime(2026, 1, 9, 23, 0, tzinfo=UTC),
        datetime(2026, 1, 10, 23, 0, tzinfo=UTC),
    )
    use_zone(zone_from("Asia/Tokyo", None))
    assert local_day(moment) == date(2026, 1, 11)
    assert utc_day_bounds(moment)[0] == datetime(2026, 1, 10, 15, 0, tzinfo=UTC)


def test_summer_time_moves_the_midnight() -> None:
    use_zone(zone_from("Europe/Oslo", None))
    assert start_of_day(date(2026, 7, 1)) == datetime(2026, 6, 30, 22, 0, tzinfo=UTC)
    # The day the clocks go forward is 23 hours long.
    start, end = utc_day_bounds(datetime(2026, 3, 29, 12, 0, tzinfo=UTC))
    assert end - start == timedelta(hours=23)


def test_minutes_ahead_of_utc_stand_in_for_a_zone_name() -> None:
    use_zone(zone_from(None, "-300"))
    assert start_of_day(date(2026, 1, 10)) == datetime(2026, 1, 10, 5, 0, tzinfo=UTC)
    use_zone(zone_from("Not/AZone", "540"))
    assert start_of_day(date(2026, 1, 10)) == datetime(2026, 1, 9, 15, 0, tzinfo=UTC)


def test_what_cannot_be_read_is_utc() -> None:
    for name, offset in ((None, None), ("", ""), ("../../etc/passwd", "abc"), (None, "99999")):
        use_zone(zone_from(name, offset))
        assert start_of_day(date(2026, 1, 10)) == datetime(2026, 1, 10, tzinfo=UTC)


def test_a_card_for_tomorrow_is_due_at_the_learners_next_midnight() -> None:
    use_zone(zone_from("America/New_York", None))
    card = Flashcard(srs_state="learning", interval_seconds=60, interval_days=0.0, ease_factor=2.5,
                     review_count=1, lapse_count=0, reps_completed=0, reps_total=2)
    # 20:00 in New York on 10 January.
    apply_review(card, rating="good", now=datetime(2026, 1, 11, 1, 0, tzinfo=UTC))
    assert card.due_at == datetime(2026, 1, 11, 5, 0, tzinfo=UTC)  # midnight in New York
