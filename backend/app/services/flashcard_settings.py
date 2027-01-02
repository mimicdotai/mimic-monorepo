"""Per-user study settings, stored as a small JSON document on the user."""

from pydantic import BaseModel, Field, field_validator


class FlashcardSettings(BaseModel):
    # Daily limits
    new_words_per_day: int = Field(default=10, ge=0, le=200)
    new_phrases_per_day: int = Field(default=5, ge=0, le=200)
    max_reviews_per_day: int = Field(default=50, ge=0, le=1000)
    # New cards a day for a deck the learner made, by deck id. A deck without an entry
    # shares the allowance of its kind of card.
    deck_new_per_day: dict[str, int] = Field(default_factory=dict)
    # Scheduling: minutes a card being learned waits after Again and after Good, and the days
    # it waits after Easy.
    learning_again_minutes: int = Field(default=1, ge=1, le=60)
    learning_good_minutes: int = Field(default=10, ge=1, le=1440)
    easy_interval_days: int = Field(default=4, ge=1, le=30)
    # The chance, in percent, of recalling a card that its next review is timed for. Higher
    # means shorter waits and more reviews.
    desired_retention: int = Field(default=90, ge=75, le=97)

    @field_validator("deck_new_per_day")
    @classmethod
    def _deck_limits(cls, value: dict[str, int]) -> dict[str, int]:
        if len(value) > 100:
            raise ValueError("Too many deck limits")
        return {str(key)[:40]: max(0, min(200, int(limit))) for key, limit in value.items()}
    # Display and audio (applied by the app)
    show_reading_on_question: bool = True
    autoplay_pronunciation: bool = False
    # Review by typing the meaning before the card turns over, instead of only recalling it.
    type_answer: bool = False
    # Colour the words of a song's lyrics by word class (noun, verb, adjective, ...).
    show_word_types: bool = True
    # Colour the words by how easy they are to look up instead (clear, several meanings,
    # not in the dictionary). Takes the place of the word-class colours while it is on.
    show_word_ease: bool = False
    # Show the short how-to text above a song's lyrics.
    show_lyrics_help: bool = True
    # In a song's lyrics, also mark the words the learner has a card for from another song.
    highlight_known_words: bool = False
    # Play line and Say it buttons on the lyrics screen.
    show_line_buttons: bool = True
    # On cards, the word in Latin letters (romaji, ...) under its reading, for languages
    # written in another script.
    show_card_romanization: bool = True
    # On the question side of a card, the lyric line the word came from. It can give the
    # answer away, so it is off unless the learner turns it on; the answer side always shows it.
    show_card_lyric: bool = False
    # Ask for the word from its meaning: the question shows the meaning, the answer the word.
    reverse_cards: bool = False
    # The same under each line of a song's lyrics. Off unless the learner turns it on.
    show_lyric_romanization: bool = False
    # AI and machine translation (DeepL). Off: nothing of this learner's goes to either;
    # meanings come from the dictionaries and lyric translations are not made or shown.
    machine_help: bool = True


def load_settings(raw: object) -> FlashcardSettings:
    """Stored settings with defaults for anything missing or no longer valid."""
    if not isinstance(raw, dict):
        return FlashcardSettings()
    defaults = FlashcardSettings().model_dump()
    merged = {**defaults, **{key: value for key, value in raw.items() if key in defaults}}
    try:
        return FlashcardSettings(**merged)
    except ValueError:
        return FlashcardSettings()


def limit_queue(cards: list, *, new_limit: int, review_limit: int, new_done: int, reviews_done: int) -> list:
    """Apply today's limits to an ordered queue.

    Cards that are mid-learning always stay, so a card started today can be finished today.
    New cards and day-based reviews each stop once today's allowance is used up.
    """
    new_left = max(0, new_limit - new_done)
    reviews_left = max(0, review_limit - reviews_done)
    kept = []
    for card in cards:
        if card.srs_state == "new":
            if new_left <= 0:
                continue
            new_left -= 1
        elif card.srs_state in {"review", "mastered"}:
            if reviews_left <= 0:
                continue
            reviews_left -= 1
        kept.append(card)
    return kept
