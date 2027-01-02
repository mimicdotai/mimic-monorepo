import asyncio
import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.auth.deps import get_current_user
from app.services.flashcard_settings import load_settings
from app.data.supported_languages import validate_language_code
from app.db.models import Flashcard, FlashcardDeck, FlashcardReview, TrackLyrics, User, UserActiveDay
from app.db.session import get_session
from app.services.dictionary_forms import BASE_FORM_LANGUAGES, base_forms
from app.services.readings import reading_for_card
from app.services.romanization import romanize_card
from app.services.flashcard_generation import (
    FlashcardConfigError,
    FlashcardDraft,
    FlashcardRateLimitError,
    check_generate_rate_limit,
    generate_flashcard_draft,
    load_track_context,
)
from app.services.key_words import pick_key_words
from app.services.lyric_timing import line_timings
from app.services.lyric_tokens import SEGMENTED_LANGUAGES
from app.services.song_knowledge import learner_card_words
from app.services.word_types import known_word_classes, lyric_word_keys
from app.services.openai_client import OpenAIError
from app.services.flashcard_srs import (
    get_review_streak,
    ReviewRating,
    format_scheduled_label,
    get_daily_overview,
    get_custom_deck_stats,
    get_deck_stats,
    get_user_decks,
    preview_labels,
    reset_deck,
    steps_from,
    use_steps,
    get_review_queue,
    record_review,
    learner_zone,
    local_day,
    start_of_day,
    use_zone,
    zone_from,
)
from zoneinfo import ZoneInfo

async def _learner_steps(
    user: Annotated[User, Depends(get_current_user)],
    time_zone: Annotated[str | None, Header(alias="X-Timezone")] = None,
    utc_offset: Annotated[str | None, Header(alias="X-Timezone-Offset")] = None,
) -> None:
    """Cards are scheduled with the steps this learner set, and their day starts at their
    own midnight: the app says where they are with every request."""
    use_steps(steps_from(load_settings(user.flashcard_settings)))
    use_zone(zone_from(time_zone, utc_offset))


router = APIRouter(prefix="/flashcards", tags=["flashcards"], dependencies=[Depends(_learner_steps)])
logger = logging.getLogger(__name__)


class GenerateFlashcardRequest(BaseModel):
    spotify_track_id: str = Field(min_length=1, max_length=64)
    selection_type: Literal["word", "verse"]
    selected_text: str = Field(min_length=1)
    context_line: str = Field(min_length=1)
    language: str | None = None


class FlashcardSourceResponse(BaseModel):
    spotify_track_id: str
    track_name: str
    artist_name: str
    lyric_snippet_start_ms: int | None = None
    lyric_snippet_label: str | None = None


class FlashcardAudioResponse(BaseModel):
    word_url: str | None = None
    example_url: str | None = None
    snippet_url: str | None = None


class FlashcardDraftResponse(BaseModel):
    front_word: str
    reading: str | None = None
    # The front in Latin letters, for languages written in another script.
    romanization: str | None = None
    meaning: str
    example_lyric: str
    example_translation: str
    notes: str | None = None
    source: FlashcardSourceResponse
    audio: FlashcardAudioResponse


class GenerateFlashcardResponse(BaseModel):
    draft: FlashcardDraftResponse


class SaveFlashcardRequest(BaseModel):
    spotify_track_id: str = Field(min_length=1, max_length=64)
    selection_type: Literal["word", "verse"]
    front_word: str = Field(min_length=1, max_length=512)
    reading: str | None = Field(default=None, max_length=512)
    meaning: str = Field(min_length=1)
    example_lyric: str = Field(min_length=1)
    example_translation: str = ""
    language: str
    is_suspended: bool = False
    notes: str | None = None
    track_name: str | None = Field(default=None, max_length=512)
    artist_name: str | None = Field(default=None, max_length=512)
    lyric_snippet_start_ms: int | None = None
    lyric_snippet_label: str | None = Field(default=None, max_length=32)
    audio_word_url: str | None = Field(default=None, max_length=2048)
    audio_example_url: str | None = Field(default=None, max_length=2048)
    audio_snippet_url: str | None = Field(default=None, max_length=2048)
    # One of the user's own decks; left out for the built-in deck of the card's type.
    deck_id: uuid.UUID | None = None


class SaveFlashcardResponse(BaseModel):
    id: uuid.UUID
    reps_completed: int
    reps_total: int
    created_at: datetime


class FlashcardResponse(BaseModel):
    id: uuid.UUID
    spotify_track_id: str
    selection_type: Literal["word", "verse"]
    front_word: str
    reading: str | None = None
    # The front in Latin letters, for languages written in another script.
    romanization: str | None = None
    meaning: str
    example_lyric: str
    example_translation: str
    notes: str | None = None
    language: str
    is_suspended: bool
    reps_completed: int
    reps_total: int
    srs_state: Literal["new", "learning", "review", "mastered"] = "new"
    due_at: datetime | None = None
    deck_id: uuid.UUID | None = None
    source: FlashcardSourceResponse
    audio: FlashcardAudioResponse
    created_at: datetime
    updated_at: datetime


class FlashcardsListResponse(BaseModel):
    total: int
    flashcards: list[FlashcardResponse]


class FlashcardSrsResponse(BaseModel):
    srs_state: Literal["new", "learning", "review", "mastered"]
    due_at: datetime
    interval_seconds: int | None = None
    interval_days: float
    ease_factor: float
    review_count: int
    lapse_count: int
    last_reviewed_at: datetime | None = None
    last_rating: ReviewRating | None = None
    # When the card would come back for each answer, shown on the rating buttons.
    next_labels: dict[str, str] = {}
    scheduled_label: str | None = None


class FlashcardReviewResponse(FlashcardResponse):
    srs: FlashcardSrsResponse


class DeckStatsResponse(BaseModel):
    # Set for a deck the user made; None for the built-in deck of this type.
    deck_id: uuid.UUID | None = None
    deck_type: Literal["vocabulary", "phrases"]
    selection_type: Literal["word", "verse"]
    label: str
    description: str
    mastered: int
    total: int
    new: int
    learning: int
    review: int
    due_today: int
    reviewed_today: int
    remaining_today: int
    # Today in cards, not answers: cards finished, and those plus the ones still to do.
    cards_done_today: int = 0
    cards_today: int = 0


class DailyFlashcardsResponse(BaseModel):
    date: datetime
    language: str | None = None
    # The two built-in decks, holding every card that is not in a deck of the user's own.
    decks: list[DeckStatsResponse]
    # The decks the user made, oldest first.
    custom_decks: list[DeckStatsResponse] = []


class ReviewSessionResponse(BaseModel):
    selection_type: Literal["word", "verse"]
    deck_type: Literal["vocabulary", "phrases"]
    label: str
    due_today: int
    reviewed_today: int
    remaining_today: int
    # How the deck's cards stand, for the line above the card: shown from the first card on.
    new: int = 0
    learning: int = 0
    review: int = 0
    queue: list[FlashcardReviewResponse]


class SubmitReviewRequest(BaseModel):
    rating: ReviewRating


class SubmitReviewResponse(BaseModel):
    flashcard_id: uuid.UUID
    rating: ReviewRating
    srs_state: Literal["new", "learning", "review", "mastered"]
    due_at: datetime
    scheduled_label: str
    # The rating buttons for this card the next time it comes up.
    next_labels: dict[str, str] = {}
    deck_progress: DeckStatsResponse


def _resolve_language(user: User, language: str | None) -> str:
    if language is not None:
        return validate_language_code(language)
    if user.preferred_language is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="language is required when no preferred_language is set on the user profile",
        )
    return validate_language_code(user.preferred_language)


def _card_reading(front_word: str, reading: str | None, selection_type: str, language: str | None) -> str | None:
    """The reading saved with a card: for a Japanese word, that of the word on the card."""
    given = reading.strip() if reading and reading.strip() else None
    return reading_for_card(front_word.strip(), given, language) if selection_type == "word" else given


def _draft_to_response(draft: FlashcardDraft, language: str | None = None) -> FlashcardDraftResponse:
    return FlashcardDraftResponse(
        front_word=draft.front_word,
        reading=draft.reading,
        romanization=romanize_card(draft.front_word, draft.reading, language),
        meaning=draft.meaning,
        example_lyric=draft.example_lyric,
        example_translation=draft.example_translation,
        notes=draft.notes,
        source=FlashcardSourceResponse(**draft.source),
        audio=FlashcardAudioResponse(**draft.audio),
    )


def _flashcard_to_response(card: Flashcard) -> FlashcardResponse:
    return FlashcardResponse(
        id=card.id,
        spotify_track_id=card.spotify_track_id,
        selection_type=card.selection_type,  # type: ignore[arg-type]
        front_word=card.front_word,
        reading=card.reading,
        romanization=romanize_card(card.front_word, card.reading, card.language),
        meaning=card.meaning,
        example_lyric=card.example_lyric,
        # A translated line saved earlier is not shown where lyrics may not be translated.
        example_translation=card.example_translation if get_settings().lyrics_may_be_translated else "",
        notes=card.notes,
        language=card.language,
        is_suspended=card.is_suspended,
        reps_completed=card.reps_completed,
        reps_total=card.reps_total,
        srs_state=card.srs_state,  # type: ignore[arg-type]
        due_at=card.due_at,
        deck_id=card.deck_id,
        source=FlashcardSourceResponse(
            spotify_track_id=card.spotify_track_id,
            track_name=card.track_name or "",
            artist_name=card.artist_name or "",
            lyric_snippet_start_ms=card.lyric_snippet_start_ms,
            lyric_snippet_label=card.lyric_snippet_label,
        ),
        audio=FlashcardAudioResponse(
            word_url=card.audio_word_url,
            example_url=card.audio_example_url,
            snippet_url=card.audio_snippet_url,
        ),
        created_at=card.created_at,
        updated_at=card.updated_at,
    )


def _srs_to_response(card: Flashcard) -> FlashcardSrsResponse:
    return FlashcardSrsResponse(
        srs_state=card.srs_state,  # type: ignore[arg-type]
        due_at=card.due_at,
        interval_seconds=card.interval_seconds,
        interval_days=card.interval_days,
        ease_factor=card.ease_factor,
        review_count=card.review_count,
        lapse_count=card.lapse_count,
        last_reviewed_at=card.last_reviewed_at,
        last_rating=card.last_rating,  # type: ignore[arg-type]
        scheduled_label=format_scheduled_label(
            due_at=card.due_at,
            interval_seconds=card.interval_seconds,
            interval_days=card.interval_days,
        ),
        next_labels=preview_labels(card),
    )


def _flashcard_to_review_response(card: Flashcard) -> FlashcardReviewResponse:
    return FlashcardReviewResponse(
        **_flashcard_to_response(card).model_dump(),
        srs=_srs_to_response(card),
    )


def _deck_stats_to_response(stats) -> DeckStatsResponse:
    return DeckStatsResponse(
        deck_id=stats.deck_id,
        deck_type=stats.deck_type,  # type: ignore[arg-type]
        selection_type=stats.selection_type,  # type: ignore[arg-type]
        label=stats.label,
        description=stats.description,
        mastered=stats.mastered,
        total=stats.total,
        new=stats.new,
        learning=stats.learning,
        review=stats.review,
        due_today=stats.due_today,
        reviewed_today=stats.reviewed_today,
        remaining_today=stats.available_now,
        cards_done_today=stats.cards_done_today,
        cards_today=stats.cards_today,
    )


def _resolve_list_language(user: User, language: str | None) -> str | None:
    raw = language or user.preferred_language
    if raw is None:
        return None
    return validate_language_code(raw)


class ReviewStreakResponse(BaseModel):
    current_streak: int
    # Best run so far; rewards stay unlocked after a streak ends.
    longest_streak: int = 0
    reviews_today: int
    reviewed_today: bool
    # One missed day a week is forgiven.
    freeze_available: bool = True
    # Days the user has opened the app; each one unlocks the next reward.
    days_active: int = 0
    last_freeze_day: date | None = None


@router.get("/streak", response_model=ReviewStreakResponse)
async def get_streak(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ReviewStreakResponse:
    """How many days in a row the user has reviewed at least one card."""
    summary, reviews_today = await get_review_streak(session, user.id)
    # The app asks for this whenever it is opened, which is what counts as a day in the app.
    await session.execute(
        pg_insert(UserActiveDay)
        .values(user_id=user.id, day=local_day(datetime.now(UTC)))
        .on_conflict_do_nothing()
    )
    await session.commit()
    days_active = await session.scalar(
        select(func.count()).select_from(UserActiveDay).where(UserActiveDay.user_id == user.id)
    )
    return ReviewStreakResponse(
        current_streak=summary.current,
        longest_streak=max(summary.longest, summary.current),
        reviews_today=reviews_today,
        reviewed_today=reviews_today > 0,
        freeze_available=summary.freeze_available,
        days_active=int(days_active or 0),
        last_freeze_day=summary.last_freeze_day,
    )


@router.get("/daily", response_model=DailyFlashcardsResponse)
async def get_daily_flashcards(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    language: Annotated[
        str | None,
        Query(description="Filter decks by language (defaults to preferred language)"),
    ] = None,
) -> DailyFlashcardsResponse:
    try:
        normalized_language = _resolve_list_language(user, language)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    day_start, decks = await get_daily_overview(
        session,
        user.id,
        language=normalized_language,
    )
    return DailyFlashcardsResponse(
        date=day_start,
        language=normalized_language,
        decks=[_deck_stats_to_response(deck) for deck in decks],
        custom_decks=[
            _deck_stats_to_response(deck)
            for deck in await get_custom_deck_stats(session, user.id, language=normalized_language)
        ],
    )


MAX_DECKS_PER_LANGUAGE = 20


class DeckRequest(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    selection_type: Literal["word", "verse"]
    language: str | None = None


class RenameDeckRequest(BaseModel):
    name: str = Field(min_length=1, max_length=40)


class DeckResponse(BaseModel):
    id: uuid.UUID
    name: str
    selection_type: Literal["word", "verse"]
    language: str


def _deck_to_response(deck: FlashcardDeck) -> DeckResponse:
    return DeckResponse(
        id=deck.id,
        name=deck.name,
        selection_type=deck.selection_type,  # type: ignore[arg-type]
        language=deck.language,
    )


def _deck_name(raw: str) -> str:
    name = " ".join(raw.split())
    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Give the deck a name")
    return name


async def _own_deck(session: AsyncSession, user: User, deck_id: uuid.UUID) -> FlashcardDeck:
    deck = await session.scalar(
        select(FlashcardDeck).where(FlashcardDeck.id == deck_id, FlashcardDeck.user_id == user.id)
    )
    if deck is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deck not found")
    return deck


async def _deck_for_card(
    session: AsyncSession, user: User, deck_id: uuid.UUID | None, *, selection_type: str, language: str
) -> uuid.UUID | None:
    """The deck a card may go into: the user's own, and for the card's kind and language."""
    if deck_id is None:
        return None
    deck = await _own_deck(session, user, deck_id)
    if deck.selection_type != selection_type or deck.language != language:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That deck is for a different kind of card or another language",
        )
    return deck.id


@router.get("/decks", response_model=list[DeckResponse])
async def list_decks(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    language: Annotated[str | None, Query()] = None,
) -> list[DeckResponse]:
    """The decks the user made, for the language being studied."""
    try:
        normalized_language = _resolve_list_language(user, language)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return [_deck_to_response(deck) for deck in await get_user_decks(session, user.id, normalized_language)]


@router.post("/decks", response_model=DeckResponse, status_code=status.HTTP_201_CREATED)
async def create_deck(
    body: DeckRequest,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> DeckResponse:
    try:
        language = _resolve_list_language(user, body.language)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if language is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Pick a language first")
    if len(await get_user_decks(session, user.id, language)) >= MAX_DECKS_PER_LANGUAGE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"You can have up to {MAX_DECKS_PER_LANGUAGE} decks of your own per language",
        )
    deck = FlashcardDeck(
        user_id=user.id, language=language, selection_type=body.selection_type, name=_deck_name(body.name)
    )
    session.add(deck)
    await session.commit()
    await session.refresh(deck)
    return _deck_to_response(deck)


class ResetDeckRequest(BaseModel):
    selection_type: Literal["word", "verse"]
    # One of the learner's own decks; none is the built-in deck of that kind.
    deck_id: uuid.UUID | None = None
    language: str | None = None


class ResetDeckResponse(BaseModel):
    cards: int


@router.post("/decks/reset", response_model=ResetDeckResponse)
async def reset_deck_progress(
    body: ResetDeckRequest,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ResetDeckResponse:
    """Every card of one deck back to new. Cards are kept; what was learned about them is not."""
    try:
        language = _resolve_list_language(user, body.language)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if language is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Pick a language first")
    deck_id = await _deck_for_card(session, user, body.deck_id, selection_type=body.selection_type, language=language)
    count = await reset_deck(
        session, user.id, selection_type=body.selection_type, language=language, deck_id=deck_id
    )
    await session.commit()
    return ResetDeckResponse(cards=count)


@router.put("/decks/{deck_id}", response_model=DeckResponse)
async def rename_deck(
    deck_id: uuid.UUID,
    body: RenameDeckRequest,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> DeckResponse:
    deck = await _own_deck(session, user, deck_id)
    deck.name = _deck_name(body.name)
    await session.commit()
    await session.refresh(deck)
    return _deck_to_response(deck)


@router.delete("/decks/{deck_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_deck(
    deck_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    """Remove a deck. Its cards are kept: they go back to the built-in deck of their type."""
    deck = await _own_deck(session, user, deck_id)
    await session.execute(
        update(Flashcard).where(Flashcard.deck_id == deck.id, Flashcard.user_id == user.id).values(deck_id=None)
    )
    await session.delete(deck)
    await session.commit()


class PracticeDay(BaseModel):
    # A day the learner studied on (UTC), and how many different cards they answered that day.
    date: date
    cards: int


class PracticeDaysResponse(BaseModel):
    language: str | None = None
    # Every card studied at least once, whenever that was.
    all_cards: int = 0
    days: list[PracticeDay] = []


class PracticeCardsResponse(BaseModel):
    cards: list[FlashcardReviewResponse]


PRACTICE_DAYS = 400
PRACTICE_CARDS = 200


def _local_day_sql(column):
    """The learner's calendar day of a stored moment, worked out by the database."""
    zone = learner_zone()
    if isinstance(zone, ZoneInfo):
        return func.date(func.timezone(zone.key, column))
    return func.date(func.timezone("UTC", column) + (zone.utcoffset(None) or timedelta()))


def _practice_deck(selection_type: str | None, deck_id: uuid.UUID | None) -> list:
    """One deck's cards: a deck of the learner's own, or the built-in deck of a kind of card.
    Without either, every deck."""
    if deck_id is not None:
        return [Flashcard.deck_id == deck_id]
    if selection_type is not None:
        return [Flashcard.selection_type == selection_type, Flashcard.deck_id.is_(None)]
    return []


@router.get("/practice/days", response_model=PracticeDaysResponse)
async def practice_days(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    language: Annotated[str | None, Query()] = None,
    selection_type: Annotated[Literal["word", "verse"] | None, Query()] = None,
    deck_id: Annotated[uuid.UUID | None, Query()] = None,
) -> PracticeDaysResponse:
    """What can be practised again: each day studied, newest first, and all studied cards."""
    try:
        normalized_language = _resolve_list_language(user, language)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    day = _local_day_sql(FlashcardReview.reviewed_at)
    stmt = (
        select(day, func.count(func.distinct(FlashcardReview.flashcard_id)))
        .join(Flashcard, Flashcard.id == FlashcardReview.flashcard_id)
        .where(FlashcardReview.user_id == user.id, Flashcard.is_suspended.is_(False))
        .group_by(day)
        .order_by(day.desc())
        .limit(PRACTICE_DAYS)
    )
    studied = select(func.count()).select_from(Flashcard).where(
        Flashcard.user_id == user.id, Flashcard.is_suspended.is_(False), Flashcard.review_count > 0
    )
    if normalized_language is not None:
        stmt = stmt.where(Flashcard.language == normalized_language)
        studied = studied.where(Flashcard.language == normalized_language)
    for part in _practice_deck(selection_type, deck_id):
        stmt = stmt.where(part)
        studied = studied.where(part)
    rows = (await session.execute(stmt)).all()
    return PracticeDaysResponse(
        language=normalized_language,
        all_cards=int(await session.scalar(studied) or 0),
        days=[PracticeDay(date=when, cards=int(count)) for when, count in rows],
    )


@router.get("/practice/cards", response_model=PracticeCardsResponse)
async def practice_cards(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    day: Annotated[date | None, Query()] = None,
    language: Annotated[str | None, Query()] = None,
    selection_type: Annotated[Literal["word", "verse"] | None, Query()] = None,
    deck_id: Annotated[uuid.UUID | None, Query()] = None,
) -> PracticeCardsResponse:
    """The cards answered on one day, or without a day every card studied so far, mixed.

    Practice changes nothing: no card's schedule, no daily limit, no streak.
    """
    try:
        normalized_language = _resolve_list_language(user, language)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    stmt = select(Flashcard).where(Flashcard.user_id == user.id, Flashcard.is_suspended.is_(False))
    if normalized_language is not None:
        stmt = stmt.where(Flashcard.language == normalized_language)
    for part in _practice_deck(selection_type, deck_id):
        stmt = stmt.where(part)
    if day is None:
        stmt = stmt.where(Flashcard.review_count > 0)
    else:
        start = start_of_day(day)
        stmt = stmt.where(
            Flashcard.id.in_(
                select(FlashcardReview.flashcard_id).where(
                    FlashcardReview.user_id == user.id,
                    FlashcardReview.reviewed_at >= start,
                    FlashcardReview.reviewed_at < start_of_day(day + timedelta(days=1)),
                )
            )
        )
    cards = list((await session.execute(stmt.order_by(func.random()).limit(PRACTICE_CARDS))).scalars().all())
    return PracticeCardsResponse(cards=[_flashcard_to_review_response(card) for card in cards])


@router.get("/review/session", response_model=ReviewSessionResponse)
async def get_review_session(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    selection_type: Annotated[Literal["word", "verse"], Query()],
    language: Annotated[str | None, Query()] = None,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
    deck_id: Annotated[uuid.UUID | None, Query()] = None,
) -> ReviewSessionResponse:
    try:
        normalized_language = _resolve_list_language(user, language)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    # One of the user's own decks, or without deck_id the built-in deck of this type.
    deck = await _own_deck(session, user, deck_id) if deck_id is not None else None
    if deck is not None:
        selection_type = deck.selection_type  # type: ignore[assignment]
        normalized_language = deck.language
    stats = await get_deck_stats(
        session,
        user.id,
        selection_type=selection_type,
        language=normalized_language,
        deck=deck,
    )
    queue = await get_review_queue(
        session,
        user.id,
        selection_type=selection_type,
        language=normalized_language,
        limit=limit,
        deck_id=deck_id,
    )

    deck_type: Literal["vocabulary", "phrases"] = (
        "vocabulary" if selection_type == "word" else "phrases"
    )
    return ReviewSessionResponse(
        selection_type=selection_type,
        deck_type=deck_type,
        label=stats.label,
        due_today=stats.due_today,
        reviewed_today=stats.reviewed_today,
        remaining_today=stats.available_now,
        new=stats.new,
        learning=stats.learning,
        review=stats.review,
        queue=[_flashcard_to_review_response(card) for card in queue],
    )


@router.post("/{flashcard_id}/review", response_model=SubmitReviewResponse)
async def submit_flashcard_review(
    flashcard_id: uuid.UUID,
    body: SubmitReviewRequest,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SubmitReviewResponse:
    result = await session.execute(
        select(Flashcard).where(
            Flashcard.id == flashcard_id,
            Flashcard.user_id == user.id,
        )
    )
    card = result.scalar_one_or_none()
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flashcard not found")
    if card.is_suspended:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Flashcard is suspended")

    srs_state_before = card.srs_state
    review_result = await record_review(
        session,
        user.id,
        card,
        rating=body.rating,
        srs_state_before=srs_state_before,
    )
    await session.commit()
    await session.refresh(card)

    deck_stats = await get_deck_stats(
        session,
        user.id,
        selection_type=card.selection_type,
        language=card.language,
        deck=await session.get(FlashcardDeck, card.deck_id) if card.deck_id else None,
    )

    return SubmitReviewResponse(
        flashcard_id=card.id,
        rating=body.rating,
        srs_state=review_result.srs_state,
        due_at=review_result.due_at,
        scheduled_label=review_result.scheduled_label,
        next_labels=preview_labels(card),
        deck_progress=_deck_stats_to_response(deck_stats),
    )


class CardKnownRequest(BaseModel):
    known: bool = True


@router.post("/{flashcard_id}/known", status_code=status.HTTP_204_NO_CONTENT)
async def set_flashcard_known(
    flashcard_id: uuid.UUID,
    body: CardKnownRequest,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    """ "I know it" on a card: the card is kept out of reviews, and its word still counts as
    known. The same call with known false brings the card back with the schedule it had.

    Nothing else on the card is touched, so the app does not have to send its text again.
    """
    card = await session.scalar(
        select(Flashcard).where(Flashcard.id == flashcard_id, Flashcard.user_id == user.id)
    )
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flashcard not found")
    card.is_suspended = body.known
    await session.commit()


@router.get("", response_model=FlashcardsListResponse)
async def list_flashcards(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    language: Annotated[
        str | None,
        Query(description="Filter by language code (e.g. ja)"),
    ] = None,
    include_suspended: Annotated[
        bool,
        Query(description="Include suspended cards"),
    ] = False,
) -> FlashcardsListResponse:
    stmt = select(Flashcard).where(Flashcard.user_id == user.id)

    if language is not None:
        try:
            normalized_language = validate_language_code(language)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        stmt = stmt.where(Flashcard.language == normalized_language)

    if not include_suspended:
        stmt = stmt.where(Flashcard.is_suspended.is_(False))

    stmt = stmt.order_by(Flashcard.created_at.desc())
    result = await session.execute(stmt)
    cards = result.scalars().all()

    return FlashcardsListResponse(
        total=len(cards),
        flashcards=[_flashcard_to_response(card) for card in cards],
    )


@router.post("/generate", response_model=GenerateFlashcardResponse)
async def generate_flashcard(
    body: GenerateFlashcardRequest,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> GenerateFlashcardResponse:
    try:
        language = _resolve_language(user, body.language)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    try:
        draft = await generate_flashcard_draft(
            session,
            user.id,
            spotify_track_id=body.spotify_track_id.strip(),
            selection_type=body.selection_type,
            selected_text=body.selected_text,
            context_line=body.context_line,
            language=language,
        )
    except FlashcardConfigError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except FlashcardRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except OpenAIError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return GenerateFlashcardResponse(draft=_draft_to_response(draft, language))


@router.post("", response_model=SaveFlashcardResponse, status_code=status.HTTP_201_CREATED)
async def save_flashcard(
    body: SaveFlashcardRequest,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SaveFlashcardResponse:
    try:
        language = validate_language_code(body.language)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    track = await load_track_context(session, user.id, body.spotify_track_id.strip())
    if track is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Track or lyrics not found",
        )

    track_name = body.track_name or track.track_name
    artist_name = body.artist_name or track.artist_name
    now = datetime.now(UTC)
    deck_id = await _deck_for_card(
        session, user, body.deck_id, selection_type=body.selection_type, language=language
    )

    flashcard = Flashcard(
        user_id=user.id,
        deck_id=deck_id,
        spotify_track_id=body.spotify_track_id.strip(),
        selection_type=body.selection_type,
        front_word=body.front_word.strip(),
        reading=_card_reading(body.front_word, body.reading, body.selection_type, language),
        meaning=body.meaning.strip(),
        example_lyric=body.example_lyric.strip(),
        example_translation=body.example_translation.strip(),
        notes=body.notes.strip() if body.notes else None,
        language=language,
        is_suspended=body.is_suspended,
        reps_completed=0,
        reps_total=2,
        track_name=track_name,
        artist_name=artist_name,
        lyric_snippet_start_ms=body.lyric_snippet_start_ms,
        lyric_snippet_label=body.lyric_snippet_label,
        audio_word_url=body.audio_word_url,
        audio_example_url=body.audio_example_url,
        audio_snippet_url=body.audio_snippet_url,
        srs_state="new",
        due_at=now,
        interval_days=0.0,
        ease_factor=2.5,
        review_count=0,
        lapse_count=0,
    )
    session.add(flashcard)
    await session.commit()
    await session.refresh(flashcard)

    return SaveFlashcardResponse(
        id=flashcard.id,
        reps_completed=flashcard.reps_completed,
        reps_total=flashcard.reps_total,
        created_at=flashcard.created_at,
    )


class KeyWordsRequest(BaseModel):
    spotify_track_id: str = Field(min_length=1, max_length=64)


class KeyWordCard(BaseModel):
    id: uuid.UUID
    front_word: str
    meaning: str


class KeyWordsResponse(BaseModel):
    created: list[KeyWordCard]


def _timestamp_label(ms: int) -> str:
    seconds = max(0, ms // 1000)
    return f"{seconds // 60}:{seconds % 60:02d}"


@router.post("/key-words", response_model=KeyWordsResponse, status_code=status.HTTP_201_CREATED)
async def add_key_words(
    body: KeyWordsRequest,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> KeyWordsResponse:
    """Make cards for the song's key words in one go: the most sung words that carry
    meaning and are not on one of the learner's cards yet."""
    track_id = body.spotify_track_id.strip()
    track = await load_track_context(session, user.id, track_id)
    if track is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track or lyrics not found")
    try:
        language = validate_language_code((track.lyrics_language or "").strip().lower())
    except ValueError:
        language = _resolve_language(user, None)
    try:
        check_generate_rate_limit(user.id)
    except FlashcardRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc

    card_words = await learner_card_words(session, user.id, language)
    kinds: dict[str, str] = {}
    if language not in SEGMENTED_LANGUAGES:
        kinds, _ = await known_word_classes(session, language, lyric_word_keys(track.lyrics_body))
    key_words = pick_key_words(track.lyrics_body, language, card_words, kinds)

    synced = await session.execute(
        select(TrackLyrics.synced_lyrics).where(TrackLyrics.spotify_track_id == track_id)
    )
    moments: dict[str, int] = {}
    for start_ms, text in line_timings(track.lyrics_body, synced.scalars().first()):
        moments.setdefault(text.strip(), start_ms)

    if language in BASE_FORM_LANGUAGES:
        # One question to the dictionary for all the words, instead of one per card.
        await base_forms([key_word.word for key_word in key_words], language)

    gate = asyncio.Semaphore(4)

    async def draft_for(key_word) -> FlashcardDraft | None:
        async with gate:
            try:
                return await generate_flashcard_draft(
                    session,
                    user.id,
                    spotify_track_id=track_id,
                    selection_type="word",
                    selected_text=key_word.word,
                    context_line=key_word.line,
                    language=language,
                    track=track,
                    rate_limited=False,
                )
            except Exception:  # one word that cannot be filled in must not lose the others
                logger.warning("Key word %r could not be filled in", key_word.word, exc_info=True)
                return None

    drafts = await asyncio.gather(*(draft_for(key_word) for key_word in key_words))
    now = datetime.now(UTC)
    cards: list[Flashcard] = []
    fronts: set[str] = set()
    for key_word, draft in zip(key_words, drafts):
        # A card without a meaning teaches nothing; the word can still be added by hand.
        if draft is None or not draft.meaning:
            continue
        # These words are carded without their ending, so two sung forms (여자는, 여자로)
        # can be the same word, or one the learner already has.
        front_word = draft.front_word if language in BASE_FORM_LANGUAGES else key_word.word
        if front_word != key_word.word and (front_word in card_words or front_word in fronts):
            continue
        fronts.add(front_word)
        start_ms = moments.get(key_word.line)
        card = Flashcard(
            user_id=user.id,
            spotify_track_id=track_id,
            selection_type="word",
            front_word=front_word,
            reading=draft.reading,
            meaning=draft.meaning,
            example_lyric=draft.example_lyric,
            example_translation=draft.example_translation,
            notes=draft.notes,
            language=language,
            is_suspended=False,
            reps_completed=0,
            reps_total=2,
            track_name=track.track_name,
            artist_name=track.artist_name,
            lyric_snippet_start_ms=start_ms,
            lyric_snippet_label=_timestamp_label(start_ms) if start_ms is not None else None,
            srs_state="new",
            due_at=now,
            interval_days=0.0,
            ease_factor=2.5,
            review_count=0,
            lapse_count=0,
        )
        session.add(card)
        cards.append(card)
    await session.commit()
    return KeyWordsResponse(
        created=[KeyWordCard(id=card.id, front_word=card.front_word, meaning=card.meaning) for card in cards]
    )


class UpdateFlashcardRequest(BaseModel):
    selection_type: Literal["word", "verse"]
    front_word: str = Field(min_length=1, max_length=512)
    reading: str | None = Field(default=None, max_length=512)
    meaning: str = Field(min_length=1)
    example_lyric: str = Field(min_length=1)
    example_translation: str = ""
    is_suspended: bool = False
    notes: str | None = None
    # The user's own deck to put the card in; None for the built-in deck. An app that does
    # not know about decks leaves this out, and then the card stays where it is.
    deck_id: uuid.UUID | None = None


@router.put("/{flashcard_id}", response_model=FlashcardResponse)
async def update_flashcard(
    flashcard_id: uuid.UUID,
    body: UpdateFlashcardRequest,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> FlashcardResponse:
    """Change a saved card's text or deck. Its review schedule is kept."""
    card = await session.scalar(
        select(Flashcard).where(Flashcard.id == flashcard_id, Flashcard.user_id == user.id)
    )
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flashcard not found")

    if "deck_id" in body.model_fields_set:
        card.deck_id = await _deck_for_card(
            session, user, body.deck_id, selection_type=body.selection_type, language=card.language
        )
    elif card.selection_type != body.selection_type:
        card.deck_id = None  # a word turned into a phrase cannot stay in a deck of words
    card.selection_type = body.selection_type
    card.front_word = body.front_word.strip()
    card.reading = _card_reading(body.front_word, body.reading, body.selection_type, card.language)
    card.meaning = body.meaning.strip()
    card.example_lyric = body.example_lyric.strip()
    # With translation off the app was sent no translated line; the empty one it sends back
    # must not wipe the line saved earlier.
    if get_settings().lyrics_may_be_translated:
        card.example_translation = body.example_translation.strip()
    card.notes = body.notes.strip() if body.notes and body.notes.strip() else None
    card.is_suspended = body.is_suspended
    await session.commit()
    await session.refresh(card)
    return _flashcard_to_response(card)


@router.delete("/{flashcard_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_flashcard(
    flashcard_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    result = await session.execute(
        select(Flashcard).where(
            Flashcard.id == flashcard_id,
            Flashcard.user_id == user.id,
        )
    )
    card = result.scalar_one_or_none()
    if card is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flashcard not found")

    await session.delete(card)
    await session.commit()
    logger.info("Deleted flashcard %s for user %s", flashcard_id, user.id)
