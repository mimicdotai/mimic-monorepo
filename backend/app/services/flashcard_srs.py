from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Flashcard, FlashcardDeck, FlashcardReview, User
from app.services.flashcard_settings import limit_queue, load_settings

SRSState = Literal["new", "learning", "review", "mastered"]
ReviewRating = Literal["again", "hard", "good", "easy"]
SelectionType = Literal["word", "verse"]

SELECTION_TO_DECK: dict[str, tuple[str, str, str]] = {
    "word": ("vocabulary", "Vocabulary", "Single words from your songs"),
    "verse": ("phrases", "Phrases", "Full lyric lines, in context"),
}

MASTERED_INTERVAL_DAYS = 21.0
LEARNING_AGAIN_SECONDS = 60
LEARNING_HARD_SECONDS = 6 * 60
LEARNING_GOOD_SECONDS = 10 * 60
EASY_INTERVAL_DAYS = 3.0


@dataclass
class DeckStats:
    deck_type: str
    selection_type: str
    label: str
    description: str
    mastered: int
    total: int
    new: int
    learning: int
    review: int
    due_today: int
    reviewed_today: int
    # Cards that can be studied right now: never-seen cards plus those whose time has come.
    available_now: int = 0
    # Set for a deck the user made; None for the built-in deck of this type.
    deck_id: uuid.UUID | None = None


@dataclass
class ReviewResult:
    flashcard: Flashcard
    rating: ReviewRating
    srs_state: SRSState
    due_at: datetime
    scheduled_label: str
    reviewed_today: int
    due_today: int


def utc_day_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    now = now or datetime.now(UTC)
    start = datetime(now.year, now.month, now.day, tzinfo=UTC)
    end = start + timedelta(days=1)
    return start, end


def format_scheduled_label(*, due_at: datetime, interval_seconds: int | None, interval_days: float) -> str:
    now = datetime.now(UTC)
    delta = due_at - now
    if interval_seconds is not None or delta.total_seconds() < 86400:
        minutes = max(1, int(delta.total_seconds() // 60))
        if minutes < 60:
            return f"<{minutes}min" if minutes > 1 else "<1min"
        hours = max(1, int(minutes // 60))
        return f"<{hours}h"
    days = max(1, int(round(interval_days)))
    if days == 1:
        return "1d"
    return f"{days}d"


def _in_deck(deck_id: uuid.UUID | None):
    """Cards of one deck: the user's own deck, or (None) the built-in one holding the rest."""
    return Flashcard.deck_id.is_(None) if deck_id is None else Flashcard.deck_id == deck_id


def _base_filters(
    user_id: uuid.UUID, selection_type: str, language: str | None, deck_id: uuid.UUID | None = None
):
    filters = [
        Flashcard.user_id == user_id,
        Flashcard.selection_type == selection_type,
        Flashcard.is_suspended.is_(False),
        _in_deck(deck_id),
    ]
    if language is not None:
        filters.append(Flashcard.language == language)
    return filters


def _is_due(card: Flashcard, *, end_of_day: datetime) -> bool:
    if card.srs_state == "mastered" and card.due_at > end_of_day:
        return False
    return card.due_at <= end_of_day


async def _count_reviews_today(
    session: AsyncSession,
    user_id: uuid.UUID,
    selection_type: str,
    language: str | None,
    day_start: datetime,
    day_end: datetime,
    deck_id: uuid.UUID | None = None,
) -> int:
    stmt = (
        select(func.count())
        .select_from(FlashcardReview)
        .join(Flashcard, Flashcard.id == FlashcardReview.flashcard_id)
        .where(
            FlashcardReview.user_id == user_id,
            FlashcardReview.reviewed_at >= day_start,
            FlashcardReview.reviewed_at < day_end,
            Flashcard.selection_type == selection_type,
            _in_deck(deck_id),
        )
    )
    if language is not None:
        stmt = stmt.where(Flashcard.language == language)
    result = await session.execute(stmt)
    return int(result.scalar_one())


async def _limited(
    session: AsyncSession,
    user_id: uuid.UUID,
    cards: list[Flashcard],
    *,
    selection_type: str,
    language: str | None,
    now: datetime,
) -> list[Flashcard]:
    """The cards from an ordered queue that today's limits still allow.

    The limits are per kind of card and shared by all decks of that kind: new words studied
    in one deck count against the new words left in the others.
    """
    settings = load_settings(await session.scalar(select(User.flashcard_settings).where(User.id == user_id)))
    day_start, day_end = utc_day_bounds(now)
    stmt = (
        select(FlashcardReview.srs_state_before, func.count())
        .join(Flashcard, Flashcard.id == FlashcardReview.flashcard_id)
        .where(
            FlashcardReview.user_id == user_id,
            FlashcardReview.reviewed_at >= day_start,
            FlashcardReview.reviewed_at < day_end,
            Flashcard.selection_type == selection_type,
        )
        .group_by(FlashcardReview.srs_state_before)
    )
    if language is not None:
        stmt = stmt.where(Flashcard.language == language)
    done = {state: int(count) for state, count in (await session.execute(stmt)).all()}
    return limit_queue(
        cards,
        new_limit=settings.new_words_per_day if selection_type == "word" else settings.new_phrases_per_day,
        review_limit=settings.max_reviews_per_day,
        new_done=done.get("new", 0),
        reviews_done=done.get("review", 0) + done.get("mastered", 0),
    )


# A card that is mid-learning and due within this time counts as ready: when nothing else is
# left, it is shown early rather than ending the session with cards still unlearned.
LEARN_AHEAD = timedelta(minutes=20)


def _is_ready(card: Flashcard, now: datetime) -> bool:
    if card.srs_state == "new" or card.due_at <= now:
        return True
    return card.srs_state == "learning" and card.due_at <= now + LEARN_AHEAD


def _queue_order(now: datetime):
    """Due learning cards, then reviews, then new cards, then learning cards shown early."""

    def key(card: Flashcard):
        if card.srs_state == "learning":
            rank = 0 if card.due_at <= now else 4
        else:
            rank = {"review": 1, "mastered": 1, "new": 2}.get(card.srs_state, 3)
        return (rank, card.due_at, card.created_at)

    return key


async def get_deck_stats(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    selection_type: str,
    language: str | None,
    now: datetime | None = None,
    deck: FlashcardDeck | None = None,
) -> DeckStats:
    """Numbers for one deck: the user's own ``deck``, or the built-in one of this type."""
    now = now or datetime.now(UTC)
    day_start, day_end = utc_day_bounds(now)
    deck_type, label, description = SELECTION_TO_DECK[selection_type]
    deck_id = deck.id if deck is not None else None
    if deck is not None:
        label, description = deck.name, "Your own deck"
    base = _base_filters(user_id, selection_type, language, deck_id)

    cards_result = await session.execute(select(Flashcard).where(*base))
    cards = cards_result.scalars().all()

    total = len(cards)
    mastered = sum(1 for card in cards if card.srs_state == "mastered")
    new = sum(1 for card in cards if card.srs_state == "new")
    learning = sum(1 for card in cards if card.srs_state == "learning")
    review = sum(1 for card in cards if card.srs_state == "review")
    due_today = sum(1 for card in cards if _is_due(card, end_of_day=day_end))
    reviewed_today = await _count_reviews_today(
        session,
        user_id,
        selection_type,
        language,
        day_start,
        day_end,
        deck_id,
    )

    return DeckStats(
        deck_id=deck_id,
        deck_type=deck_type,
        selection_type=selection_type,
        label=label,
        description=description,
        mastered=mastered,
        total=total,
        new=new,
        learning=learning,
        review=review,
        due_today=due_today,
        reviewed_today=reviewed_today,
        available_now=len(
            await _limited(
                session,
                user_id,
                sorted((card for card in cards if _is_ready(card, now)), key=_queue_order(now)),
                selection_type=selection_type,
                language=language,
                now=now,
            )
        ),
    )


FREEZE_EVERY_DAYS = 7


@dataclass(frozen=True)
class StreakSummary:
    current: int
    longest: int
    # True when a missed day would be forgiven right now.
    freeze_available: bool
    # The most recent missed day that a freeze covered in the current streak, if any.
    last_freeze_day: date | None


def summarize_streak(days: set[date], today: date) -> StreakSummary:
    """Streaks over the days with a review, forgiving one missed day a week.

    A single missed day between two reviewed days does not break a streak, as long as no
    other day was forgiven in the seven days before it. Forgiven days keep the streak alive
    but do not add to its length. Today not being reviewed yet never breaks anything.
    """
    longest = 0
    length = 0
    previous: date | None = None
    last_freeze: date | None = None
    run_freeze: date | None = None

    def can_freeze(missed: date) -> bool:
        return last_freeze is None or (missed - last_freeze).days >= FREEZE_EVERY_DAYS

    for day in sorted(days):
        gap = (day - previous).days if previous else None
        missed = previous + timedelta(days=1) if previous else None
        if gap == 1:
            length += 1
        elif gap == 2 and missed is not None and can_freeze(missed):
            last_freeze = run_freeze = missed
            length += 1
        else:
            length = 1
            run_freeze = None
        longest = max(longest, length)
        previous = day

    current = 0
    if previous is not None:
        since = (today - previous).days
        if since <= 1:
            current = length
        elif since == 2 and can_freeze(today - timedelta(days=1)):
            # Yesterday was missed and is forgiven, provided the user reviews today.
            current = length
            last_freeze = run_freeze = today - timedelta(days=1)
    if current == 0:
        run_freeze = None

    return StreakSummary(
        current=current,
        longest=longest,
        freeze_available=can_freeze(today),
        last_freeze_day=run_freeze,
    )


def streak_from_days(days: set[date], today: date) -> int:
    return summarize_streak(days, today).current


def longest_streak(days: set[date]) -> int:
    return summarize_streak(days, max(days) if days else date.min).longest


async def get_review_streak(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    now: datetime | None = None,
) -> tuple[StreakSummary, int]:
    """(streak summary, reviews done today), by UTC day like the rest of the schedule."""
    now = now or datetime.now(UTC)
    today = now.astimezone(UTC).date()
    result = await session.execute(
        select(FlashcardReview.reviewed_at).where(
            FlashcardReview.user_id == user_id,
            FlashcardReview.reviewed_at >= now - timedelta(days=400),
        )
    )
    review_days = [reviewed_at.astimezone(UTC).date() for reviewed_at in result.scalars().all()]
    return summarize_streak(set(review_days), today), sum(1 for day in review_days if day == today)


async def get_daily_overview(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    language: str | None,
    now: datetime | None = None,
) -> tuple[datetime, list[DeckStats]]:
    now = now or datetime.now(UTC)
    day_start, _ = utc_day_bounds(now)
    decks = [
        await get_deck_stats(session, user_id, selection_type="word", language=language, now=now),
        await get_deck_stats(session, user_id, selection_type="verse", language=language, now=now),
    ]
    return day_start, decks


async def get_user_decks(session: AsyncSession, user_id: uuid.UUID, language: str | None) -> list[FlashcardDeck]:
    """The decks the user made, oldest first."""
    stmt = select(FlashcardDeck).where(FlashcardDeck.user_id == user_id).order_by(FlashcardDeck.created_at)
    if language is not None:
        stmt = stmt.where(FlashcardDeck.language == language)
    return list((await session.execute(stmt)).scalars().all())


async def get_custom_deck_stats(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    language: str | None,
    now: datetime | None = None,
) -> list[DeckStats]:
    now = now or datetime.now(UTC)
    return [
        await get_deck_stats(
            session, user_id, selection_type=deck.selection_type, language=deck.language, now=now, deck=deck
        )
        for deck in await get_user_decks(session, user_id, language)
    ]


async def get_review_queue(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    selection_type: str,
    language: str | None,
    limit: int | None = None,
    now: datetime | None = None,
    deck_id: uuid.UUID | None = None,
) -> list[Flashcard]:
    now = now or datetime.now(UTC)
    base = _base_filters(user_id, selection_type, language, deck_id)

    stmt = (
        select(Flashcard)
        .where(
            *base,
            or_(
                Flashcard.srs_state == "new",
                Flashcard.due_at <= now,
                and_(Flashcard.srs_state == "learning", Flashcard.due_at <= now + LEARN_AHEAD),
            ),
        )
        .order_by(Flashcard.due_at.asc(), Flashcard.created_at.asc())
    )
    result = await session.execute(stmt)
    cards = sorted(result.scalars().all(), key=_queue_order(now))
    cards = await _limited(session, user_id, cards, selection_type=selection_type, language=language, now=now)
    if limit is not None:
        cards = cards[:limit]
    return cards


def _on_last_learning_step(card: Flashcard) -> bool:
    """True once the card has reached the final (10 minute) learning step."""
    return card.srs_state == "learning" and (card.interval_seconds or 0) >= LEARNING_GOOD_SECONDS


def _schedule_learning(*, rating: ReviewRating, now: datetime) -> tuple[SRSState, datetime, int | None, float]:
    if rating == "again":
        return "learning", now + timedelta(seconds=LEARNING_AGAIN_SECONDS), LEARNING_AGAIN_SECONDS, 0.0
    if rating == "hard":
        return "learning", now + timedelta(seconds=LEARNING_HARD_SECONDS), LEARNING_HARD_SECONDS, 0.0
    if rating == "good":
        return "learning", now + timedelta(seconds=LEARNING_GOOD_SECONDS), LEARNING_GOOD_SECONDS, 0.0
    return "review", now + timedelta(days=EASY_INTERVAL_DAYS), None, EASY_INTERVAL_DAYS


def _graduate_to_review(*, rating: ReviewRating, ease_factor: float, now: datetime) -> tuple[SRSState, datetime, int | None, float, float]:
    if rating == "easy":
        interval_days = EASY_INTERVAL_DAYS
        ease_factor = min(ease_factor + 0.15, 3.0)
    else:
        interval_days = 1.0
    srs_state: SRSState = "mastered" if interval_days >= MASTERED_INTERVAL_DAYS else "review"
    return srs_state, now + timedelta(days=interval_days), None, interval_days, ease_factor


def _schedule_review(
    *,
    rating: ReviewRating,
    ease_factor: float,
    interval_days: float,
    now: datetime,
) -> tuple[SRSState, datetime, int | None, float, float]:
    if rating == "again":
        return "learning", now + timedelta(seconds=LEARNING_AGAIN_SECONDS), LEARNING_AGAIN_SECONDS, 0.0, max(1.3, ease_factor - 0.2)

    if rating == "hard":
        next_interval = max(1.0, interval_days * 1.2)
        ease_factor = max(1.3, ease_factor - 0.15)
    elif rating == "good":
        next_interval = max(1.0, interval_days * ease_factor)
    else:
        next_interval = max(1.0, interval_days * ease_factor * 1.3)
        ease_factor = min(ease_factor + 0.15, 3.0)

    srs_state: SRSState = "mastered" if next_interval >= MASTERED_INTERVAL_DAYS else "review"
    return srs_state, now + timedelta(days=next_interval), None, next_interval, ease_factor


def apply_review(card: Flashcard, *, rating: ReviewRating, now: datetime | None = None) -> ReviewResult:
    now = now or datetime.now(UTC)
    state_before = card.srs_state
    ease_factor = card.ease_factor
    srs_state: SRSState
    due_at: datetime
    interval_seconds: int | None
    interval_days: float

    if card.srs_state == "new":
        if rating == "easy":
            srs_state, due_at, interval_seconds, interval_days, ease_factor = _graduate_to_review(
                rating=rating,
                ease_factor=ease_factor,
                now=now,
            )
        else:
            srs_state, due_at, interval_seconds, interval_days = _schedule_learning(rating=rating, now=now)
    elif card.srs_state == "learning":
        # Learning steps are 1 min -> 10 min. "Good" on the last step, or "Easy" at any
        # point, graduates the card to day-based spaced reviews.
        if rating == "easy" or (rating == "good" and _on_last_learning_step(card)):
            srs_state, due_at, interval_seconds, interval_days, ease_factor = _graduate_to_review(
                rating=rating,
                ease_factor=ease_factor,
                now=now,
            )
        else:
            srs_state, due_at, interval_seconds, interval_days = _schedule_learning(rating=rating, now=now)
    elif card.srs_state in {"review", "mastered"}:
        if rating == "again":
            card.lapse_count += 1
            srs_state = "learning"
            due_at = now + timedelta(seconds=LEARNING_AGAIN_SECONDS)
            interval_seconds = LEARNING_AGAIN_SECONDS
            interval_days = 0.0
            ease_factor = max(1.3, ease_factor - 0.2)
        else:
            srs_state, due_at, interval_seconds, interval_days, ease_factor = _schedule_review(
                rating=rating,
                ease_factor=ease_factor,
                interval_days=max(card.interval_days, 1.0),
                now=now,
            )
    else:
        srs_state, due_at, interval_seconds, interval_days = _schedule_learning(rating=rating, now=now)

    card.srs_state = srs_state
    card.due_at = due_at
    card.interval_seconds = interval_seconds
    card.interval_days = interval_days
    card.ease_factor = ease_factor
    card.review_count += 1
    card.last_reviewed_at = now
    card.last_rating = rating

    # Legacy counter, kept in step with the schedule: full only while the card is mastered.
    card.reps_completed = card.reps_total if srs_state == "mastered" else 0

    scheduled_label = format_scheduled_label(
        due_at=due_at,
        interval_seconds=interval_seconds,
        interval_days=interval_days,
    )

    return ReviewResult(
        flashcard=card,
        rating=rating,
        srs_state=srs_state,  # type: ignore[arg-type]
        due_at=due_at,
        scheduled_label=scheduled_label,
        reviewed_today=0,
        due_today=0,
    )


async def record_review(
    session: AsyncSession,
    user_id: uuid.UUID,
    card: Flashcard,
    *,
    rating: ReviewRating,
    srs_state_before: str,
    now: datetime | None = None,
) -> ReviewResult:
    now = now or datetime.now(UTC)
    result = apply_review(card, rating=rating, now=now)

    review_log = FlashcardReview(
        flashcard_id=card.id,
        user_id=user_id,
        rating=rating,
        srs_state_before=srs_state_before,
        srs_state_after=result.srs_state,
        due_at_after=result.due_at,
        reviewed_at=now,
    )
    session.add(review_log)
    await session.flush()

    day_start, day_end = utc_day_bounds(now)
    result.reviewed_today = await _count_reviews_today(
        session,
        user_id,
        card.selection_type,
        card.language,
        day_start,
        day_end,
    )
    stats = await get_deck_stats(
        session,
        user_id,
        selection_type=card.selection_type,
        language=card.language,
        now=now,
    )
    result.due_today = stats.due_today
    return result
