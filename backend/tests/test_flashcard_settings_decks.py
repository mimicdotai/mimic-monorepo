from app.services.flashcard_settings import FlashcardSettings, load_settings


def test_a_deck_can_have_its_own_number_of_new_cards() -> None:
    settings = load_settings({"new_words_per_day": 5, "deck_new_per_day": {"abc": 12, "big": 999, "low": -3}})
    assert settings.new_words_per_day == 5
    assert settings.deck_new_per_day == {"abc": 12, "big": 200, "low": 0}


def test_settings_saved_before_deck_limits_still_load() -> None:
    assert load_settings({"new_words_per_day": 7}).deck_new_per_day == {}
    assert FlashcardSettings().deck_new_per_day == {}
