from types import SimpleNamespace

from app.services.flashcard_settings import FlashcardSettings, limit_queue, load_settings


def cards(*states: str) -> list:
    return [SimpleNamespace(srs_state=state, name=f"{state}-{index}") for index, state in enumerate(states)]


def test_missing_or_broken_settings_fall_back_to_defaults() -> None:
    assert load_settings(None) == FlashcardSettings()
    assert load_settings({"new_words_per_day": 3, "unknown": 1}).new_words_per_day == 3
    assert load_settings({"new_words_per_day": -5}) == FlashcardSettings()


def test_new_cards_stop_at_the_daily_allowance() -> None:
    queue = cards("new", "new", "new")
    assert len(limit_queue(queue, new_limit=5, review_limit=50, new_done=3, reviews_done=0)) == 2
    assert limit_queue(queue, new_limit=2, review_limit=50, new_done=2, reviews_done=0) == []


def test_learning_cards_are_never_held_back() -> None:
    queue = cards("learning", "review", "new", "learning")
    kept = limit_queue(queue, new_limit=0, review_limit=0, new_done=0, reviews_done=0)
    assert [card.srs_state for card in kept] == ["learning", "learning"]


def test_reviews_stop_at_the_daily_cap() -> None:
    queue = cards("review", "mastered", "review")
    assert len(limit_queue(queue, new_limit=10, review_limit=4, new_done=0, reviews_done=2)) == 2


def test_marking_known_words_is_off_until_chosen():
    from app.services.flashcard_settings import load_settings

    assert load_settings({}).highlight_known_words is False
    assert load_settings({"highlight_known_words": True}).highlight_known_words is True
    assert load_settings({}).show_line_buttons is True
    assert load_settings({"show_line_buttons": False}).show_line_buttons is False
    assert load_settings({}).show_word_ease is False
    assert load_settings({"show_word_ease": True}).show_word_ease is True
