from __future__ import annotations

import hashlib
import uuid
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Literal

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Flashcard, FlashcardDeck, FlashcardReview, User
from app.services import fsrs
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
# The first interval of a card rated Easy before it has been learned, as in Anki.
EASY_INTERVAL_DAYS = 4.0


@dataclass(frozen=True)
class Steps:
    """How long a card waits after each answer while it is being learned, and after Easy."""

    again_seconds: int = LEARNING_AGAIN_SECONDS
    hard_seconds: int = LEARNING_HARD_SECONDS
    good_seconds: int = LEARNING_GOOD_SECONDS
    easy_days: float = EASY_INTERVAL_DAYS
    # The chance of recalling a card that its next review is timed for.
    retention: float = fsrs.DEFAULT_RETENTION


def steps_from(settings) -> Steps:
    """The learner's own steps. Hard sits between Again and Good, as 6 minutes does between 1 and 10."""
    again = settings.learning_again_minutes * 60
    good = max(again, settings.learning_good_minutes * 60)
    return Steps(
        again_seconds=again,
        hard_seconds=max(again, min(good, round(good * 0.6))),
        good_seconds=good,
        easy_days=float(settings.easy_interval_days),
        retention=settings.desired_retention / 100,
    )


# The steps of the learner whose request is being answered; the defaults outside a request.
_current_steps: ContextVar[Steps] = ContextVar("flashcard_steps", default=Steps())


def use_steps(steps: Steps) -> None:
    _current_steps.set(steps)


def _steps() -> Steps:
    return _current_steps.get()

MINIMUM_EASE = 1.3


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
    # Today counted in cards, not answers: the cards finished for today, and those plus the
    # ones still to do. A card answered five times is one card.
    cards_done_today: int = 0
    cards_today: int = 0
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


# Where the learner whose request is being answered is: their day starts at their own
# midnight. UTC outside a request, and for an app that does not say.
_current_zone: ContextVar[tzinfo] = ContextVar("flashcard_zone", default=UTC)


def zone_from(name: str | None, offset_minutes: str | None) -> tzinfo:
    """The learner's time zone from what the app sent: a zone name ("Europe/Oslo"), which
    knows about summer time, or else minutes ahead of UTC. UTC when neither is usable."""
    if name:
        try:
            return ZoneInfo(name.strip())
        except (ValueError, OSError, ZoneInfoNotFoundError):
            pass
    try:
        minutes = int((offset_minutes or "").strip())
    except ValueError:
        return UTC
    return timezone(timedelta(minutes=minutes)) if -14 * 60 <= minutes <= 14 * 60 else UTC


def use_zone(zone: tzinfo) -> None:
    _current_zone.set(zone)


def learner_zone() -> tzinfo:
    return _current_zone.get()


def local_day(moment: datetime) -> date:
    """The learner's calendar day at this moment."""
    return moment.astimezone(learner_zone()).date()


def start_of_day(day: date) -> datetime:
    """Midnight at the start of a learner's day, as a moment in UTC."""
    return datetime.combine(day, time.min, tzinfo=learner_zone()).astimezone(UTC)


def utc_day_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    """The learner's today, from their midnight to their next midnight, as moments in UTC."""
    today = local_day(now or datetime.now(UTC))
    return start_of_day(today), start_of_day(today + timedelta(days=1))


def format_scheduled_label(*, due_at: datetime, interval_seconds: int | None, interval_days: float) -> str:
    if interval_seconds is not None:
        # A learning step, counted in minutes from the moment of the review.
        minutes = max(1, interval_seconds // 60)
        if minutes < 60:
            return f"<{minutes}min" if minutes > 1 else "<1min"
        return f"<{max(1, minutes // 60)}h"
    days = max(1, int(round(interval_days)))
    if days < 30:
        return f"{days}d"
    if days < 365:
        return f"{days / 30:.1f}mo".replace(".0mo", "mo")
    return f"{days / 365:.1f}y".replace(".0y", "y")


def _due_in_days(now: datetime, days: float) -> datetime:
    """When a card with this interval comes back: at the start of that day, not the same
    hour. A card reviewed late one evening is ready the next morning, as in Anki."""
    return start_of_day(local_day(now) + timedelta(days=max(1, int(round(days)))))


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
    deck_id: uuid.UUID | None = None,
) -> list[Flashcard]:
    """The cards from an ordered queue that today's limits still allow.

    The limits are per kind of card and shared by all decks of that kind: new words studied
    in one deck count against the new words left in the others. A deck the learner gave its
    own number of new cards a day is counted by itself instead.
    """
    settings = load_settings(await session.scalar(select(User.flashcard_settings).where(User.id == user_id)))
    own_new_limit = settings.deck_new_per_day.get(str(deck_id)) if deck_id is not None else None
    new_done_in_deck = 0
    if own_new_limit is not None:
        start, end = utc_day_bounds(now)
        new_done_in_deck = int(
            await session.scalar(
                select(func.count())
                .select_from(FlashcardReview)
                .join(Flashcard, Flashcard.id == FlashcardReview.flashcard_id)
                .where(
                    FlashcardReview.user_id == user_id,
                    FlashcardReview.reviewed_at >= start,
                    FlashcardReview.reviewed_at < end,
                    FlashcardReview.srs_state_before == "new",
                    Flashcard.deck_id == deck_id,
                )
            )
            or 0
        )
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
    if own_new_limit is None and settings.deck_new_per_day:
        # New cards studied in a deck with its own number do not use up the shared allowance.
        own_decks = []
        for key in settings.deck_new_per_day:
            try:
                own_decks.append(uuid.UUID(key))
            except ValueError:
                continue
        if own_decks:
            elsewhere = await session.scalar(
                stmt.with_only_columns(func.count())
                .group_by(None)
                .where(FlashcardReview.srs_state_before == "new", Flashcard.deck_id.in_(own_decks))
            )
            done["new"] = max(0, done.get("new", 0) - int(elsewhere or 0))
    return limit_queue(
        cards,
        new_limit=own_new_limit
        if own_new_limit is not None
        else (settings.new_words_per_day if selection_type == "word" else settings.new_phrases_per_day),
        review_limit=settings.max_reviews_per_day,
        new_done=new_done_in_deck if own_new_limit is not None else done.get("new", 0),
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
    """Due learning cards, then reviews, then new cards, then learning cards shown early.

    Reviews and new cards come in a mixed order, not the order they were added in, so cards
    made from one song line do not follow each other. The mix is the same all day: the next
    cards do not change each time the queue is asked for.
    """
    day = local_day(now).isoformat()

    def key(card: Flashcard):
        if card.srs_state == "learning":
            # Cards being learned keep their times: a card comes back when its step is over.
            return (0 if card.due_at <= now else 4, card.due_at.isoformat(), "")
        rank = {"review": 1, "mastered": 1, "new": 2}.get(card.srs_state, 3)
        return (rank, hashlib.sha256(f"{day}:{card.id}".encode()).hexdigest(), "")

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

    available = await _limited(
        session,
        user_id,
        sorted((card for card in cards if _is_ready(card, now)), key=_queue_order(now)),
        selection_type=selection_type,
        language=language,
        now=now,
        deck_id=deck_id,
    )
    # Still to do today: what can be studied now, and cards being learned that come back later.
    waiting = {card.id for card in available} | {card.id for card in cards if card.srs_state == "learning"}
    answered = set(
        (
            await session.execute(
                select(FlashcardReview.flashcard_id)
                .where(
                    FlashcardReview.user_id == user_id,
                    FlashcardReview.reviewed_at >= day_start,
                    FlashcardReview.reviewed_at < day_end,
                    FlashcardReview.srs_state_before != "reset",
                )
                .distinct()
            )
        ).scalars()
    )
    done = {card.id for card in cards if card.id in answered} - waiting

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
        available_now=len(available),
        cards_done_today=len(done),
        cards_today=len(done) + len(waiting),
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
    """(streak summary, reviews done today), by the learner's day like the rest of the schedule."""
    now = now or datetime.now(UTC)
    today = local_day(now)
    result = await session.execute(
        select(FlashcardReview.reviewed_at).where(
            FlashcardReview.user_id == user_id,
            FlashcardReview.reviewed_at >= now - timedelta(days=400),
        )
    )
    review_days = [local_day(reviewed_at) for reviewed_at in result.scalars().all()]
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


async def reset_deck(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    selection_type: str,
    language: str | None,
    deck_id: uuid.UUID | None,
    now: datetime | None = None,
) -> int:
    """Every card of a deck back to new, as if never studied. The cards themselves are kept."""
    now = now or datetime.now(UTC)
    result = await session.execute(select(Flashcard).where(*_base_filters(user_id, selection_type, language, deck_id)))
    cards = list(result.scalars().all())
    for card in cards:
        card.srs_state = "new"
        card.due_at = now
        card.interval_seconds = None
        card.interval_days = 0.0
        card.ease_factor = 2.5
        card.stability = card.difficulty = None
        card.review_count = 0
        card.lapse_count = 0
        card.last_reviewed_at = None
        card.last_rating = None
        card.reps_completed = 0
    # What was studied in the deck earlier today no longer counts against today's limits:
    # without this a deck reset after a day's study has nothing left to offer until tomorrow.
    if cards:
        day_start, day_end = utc_day_bounds(now)
        await session.execute(
            update(FlashcardReview)
            .where(
                FlashcardReview.user_id == user_id,
                FlashcardReview.flashcard_id.in_([card.id for card in cards]),
                FlashcardReview.reviewed_at >= day_start,
                FlashcardReview.reviewed_at < day_end,
            )
            .values(srs_state_before="reset")
        )
    return len(cards)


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
    cards = await _limited(
        session, user_id, cards, selection_type=selection_type, language=language, now=now, deck_id=deck_id
    )
    if limit is not None:
        cards = cards[:limit]
    return cards


def _on_last_learning_step(card: Flashcard) -> bool:
    """True once the card has reached the final (10 minute) learning step."""
    return card.srs_state == "learning" and (card.interval_seconds or 0) >= _steps().good_seconds


def _schedule_learning(*, rating: ReviewRating, now: datetime) -> tuple[SRSState, datetime, int | None, float]:
    if rating == "again":
        return "learning", now + timedelta(seconds=_steps().again_seconds), _steps().again_seconds, 0.0
    if rating == "hard":
        return "learning", now + timedelta(seconds=_steps().hard_seconds), _steps().hard_seconds, 0.0
    if rating == "good":
        return "learning", now + timedelta(seconds=_steps().good_seconds), _steps().good_seconds, 0.0
    return "review", _due_in_days(now, _steps().easy_days), None, _steps().easy_days


def _graduate_to_review(*, rating: ReviewRating, ease_factor: float, now: datetime) -> tuple[SRSState, datetime, int | None, float, float]:
    if rating == "easy":
        interval_days = _steps().easy_days
        ease_factor = ease_factor + 0.15
    else:
        interval_days = 1.0
    srs_state: SRSState = "mastered" if interval_days >= MASTERED_INTERVAL_DAYS else "review"
    return srs_state, _due_in_days(now, interval_days), None, interval_days, ease_factor


def _memory_after(card: Flashcard, rating: ReviewRating, now: datetime) -> tuple[float, float]:
    """The card's (stability, difficulty) once this answer is counted."""
    if card.stability is None or card.difficulty is None:
        if card.srs_state not in {"review", "mastered"}:
            # A card's first showing offers only "Again" and "Easy", so Easy there means
            # "I knew it", not "trivially easy": it starts as a card that was known, not as
            # one that will hardly ever need reviewing.
            return fsrs.initial("good" if rating == "easy" and card.srs_state == "new" else rating)
        # Scheduled before the memory model: start from what the old schedule knew.
        stability, difficulty = fsrs.from_old_schedule(max(card.interval_days, 1.0), card.ease_factor)
    else:
        stability, difficulty = card.stability, card.difficulty
    # Counted in the learner's calendar days, as the schedule is: a card answered late one
    # evening and again the next morning was seen a day apart.
    if card.last_reviewed_at:
        elapsed = (local_day(now) - local_day(card.last_reviewed_at)).days
    else:
        elapsed = round(card.interval_days)
    return fsrs.after_answer(stability, difficulty, max(0, elapsed), rating)


def _schedule_review(card: Flashcard, *, rating: ReviewRating, now: datetime) -> tuple[SRSState, datetime, int | None, float]:
    """The next interval of a card in day-based review: the days until the chance of
    recalling it falls to the learner's target, given how well it is remembered after this
    answer. A card recalled late, when it was nearly forgotten, earns a longer wait than one
    recalled early; a hard card earns less than an easy one. Each answer gives at least a
    day more than the one below it."""
    days = {
        answer: fsrs.interval_days(_memory_after(card, answer, now)[0], _steps().retention)
        for answer in ("hard", "good", "easy")
    }
    days["good"] = max(days["good"], days["hard"] + 1)
    days["easy"] = max(days["easy"], days["good"] + 1)
    next_interval = float(days[rating])
    srs_state: SRSState = "mastered" if next_interval >= MASTERED_INTERVAL_DAYS else "review"
    return srs_state, _due_in_days(now, next_interval), None, next_interval


RATINGS: tuple[ReviewRating, ...] = ("again", "hard", "good", "easy")


def preview_labels(card: Flashcard, *, now: datetime | None = None) -> dict[str, str]:
    """When the card would come back for each answer ("<10min", "3d"), without changing it."""
    now = now or datetime.now(UTC)
    labels: dict[str, str] = {}
    for rating in RATINGS:
        copy = Flashcard(
            srs_state=card.srs_state,
            due_at=card.due_at,
            interval_seconds=card.interval_seconds,
            interval_days=card.interval_days,
            ease_factor=card.ease_factor,
            stability=card.stability,
            difficulty=card.difficulty,
            last_reviewed_at=card.last_reviewed_at,
            review_count=card.review_count,
            lapse_count=card.lapse_count,
            reps_completed=card.reps_completed,
            reps_total=card.reps_total,
        )
        labels[rating] = apply_review(copy, rating=rating, now=now).scheduled_label
    return labels


def apply_review(card: Flashcard, *, rating: ReviewRating, now: datetime | None = None) -> ReviewResult:
    now = now or datetime.now(UTC)
    state_before = card.srs_state
    ease_factor = card.ease_factor
    srs_state: SRSState
    due_at: datetime
    interval_seconds: int | None
    interval_days: float
    stability, difficulty = _memory_after(card, rating, now)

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
        # A card that has come back: "Good" means understood, show it tomorrow, and "Easy"
        # sends it further. Both graduate it to day-based reviews. "Again" and "Hard" keep
        # it in the session.
        if rating in ("easy", "good"):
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
            due_at = now + timedelta(seconds=_steps().again_seconds)
            interval_seconds = _steps().again_seconds
            interval_days = 0.0
            ease_factor = max(MINIMUM_EASE, ease_factor - 0.2)
        else:
            srs_state, due_at, interval_seconds, interval_days = _schedule_review(card, rating=rating, now=now)
    else:
        srs_state, due_at, interval_seconds, interval_days = _schedule_learning(rating=rating, now=now)

    card.srs_state = srs_state
    card.due_at = due_at
    card.interval_seconds = interval_seconds
    card.interval_days = interval_days
    card.ease_factor = ease_factor
    card.stability, card.difficulty = stability, difficulty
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
