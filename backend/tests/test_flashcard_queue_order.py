import uuid
from datetime import UTC, datetime, timedelta

from app.db.models import Flashcard
from app.services.flashcard_srs import _queue_order

NOW = datetime(2026, 1, 1, 12, tzinfo=UTC)


def _card(state: str, minutes: int, due: datetime | None = None) -> Flashcard:
    return Flashcard(
        id=uuid.uuid4(), srs_state=state, due_at=due or NOW - timedelta(hours=1),
        created_at=NOW - timedelta(days=10) + timedelta(minutes=minutes),
    )  # fmt: skip


def test_new_cards_do_not_come_in_the_order_they_were_added() -> None:
    cards = [_card("new", index) for index in range(30)]
    queue = sorted(cards, key=_queue_order(NOW))
    assert queue != cards and set(map(id, queue)) == set(map(id, cards))
    # The same all day, and different the next.
    assert sorted(reversed(cards), key=_queue_order(NOW + timedelta(hours=3))) == queue
    assert sorted(cards, key=_queue_order(NOW + timedelta(days=1))) != queue


def test_kinds_of_cards_keep_their_places() -> None:
    late = _card("learning", 0, NOW + timedelta(minutes=5))
    soon = _card("learning", 1, NOW - timedelta(minutes=5))
    sooner = _card("learning", 2, NOW - timedelta(minutes=9))
    cards = [late, *[_card("new", i) for i in range(5)], *[_card("review", i) for i in range(5)], soon, sooner]
    queue = sorted(cards, key=_queue_order(NOW))
    assert queue[:2] == [sooner, soon] and queue[-1] is late
    assert [card.srs_state for card in queue[2:12]] == ["review"] * 5 + ["new"] * 5
