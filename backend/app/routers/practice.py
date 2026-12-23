"""Practice made from the learner's own vocabulary."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.db.models import Flashcard, Playlist, PlaylistTrack, TrackLyrics, User
from app.db.session import get_session
from app.services import sentence_builder

router = APIRouter(prefix="/practice", tags=["practice"])


class SentenceWord(BaseModel):
    word: str
    meaning: str


class PracticeSentence(BaseModel):
    # The sentence cut into its words, in order.
    pieces: list[str]
    text: str
    translation: str
    romanization: str | None = None
    # The saved words the sentence was made around.
    words: list[SentenceWord]


class PracticeSentencesResponse(BaseModel):
    language: str | None = None
    sentences: list[PracticeSentence] = []
    # Why there are none: no language picked, too few saved words, or the writer is not answering.
    reason: Literal["no_language", "few_words", "unavailable"] | None = None
    saved_words: int = 0


@router.get("/sentences", response_model=PracticeSentencesResponse)
async def practice_sentences(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    count: Annotated[int, Query(ge=1, le=8)] = 5,
) -> PracticeSentencesResponse:
    """New sentences made from the words the learner has saved."""
    language = (user.preferred_language or "").strip().lower()
    if not language:
        return PracticeSentencesResponse(reason="no_language")
    rows = await session.execute(
        select(Flashcard).where(
            Flashcard.user_id == user.id,
            Flashcard.language == language,
            Flashcard.selection_type == "word",
            Flashcard.is_suspended.is_(False),
        )
    )
    words = sentence_builder.pick_words(list(rows.scalars().all()))
    if len(words) < sentence_builder.FEWEST_WORDS:
        return PracticeSentencesResponse(language=language, reason="few_words", saved_words=len(words))
    built = await sentence_builder.build_sentences(words, language, count)
    if not built:
        return PracticeSentencesResponse(language=language, reason="unavailable", saved_words=len(words))
    return PracticeSentencesResponse(
        language=language,
        saved_words=len(words),
        sentences=[
            PracticeSentence(
                pieces=sentence.pieces,
                text=sentence.text,
                translation=sentence.translation,
                romanization=sentence.romanization,
                words=[SentenceWord(word=saved.word, meaning=saved.meaning) for saved in sentence.words],
            )
            for sentence in built
        ],
    )


class WordSentenceRequest(BaseModel):
    english: str = Field(min_length=1, max_length=120)


class LyricPlaceResponse(BaseModel):
    spotify_track_id: str
    track_name: str
    artist_name: str
    line: str
    found: str


class SentenceWordResponse(BaseModel):
    # The word as written in the sentence, and its dictionary form.
    text: str
    base: str
    reading: str | None = None
    meaning: str
    # Lines of the learner's own songs that hold the word; empty when none does.
    lyrics: list[LyricPlaceResponse] = []
    # The learner already has a card for it.
    has_card: bool = False


class WordSentenceResponse(BaseModel):
    language: str
    # Empty when no sentence could be made.
    word: str = ""
    reading: str | None = None
    sentence: str = ""
    translation: str = ""
    romanization: str | None = None
    # Lines of the learner's own songs that hold the word.
    lyrics: list[LyricPlaceResponse] = []
    # The sentence word by word.
    words: list[SentenceWordResponse] = []


@router.post("/sentence", response_model=WordSentenceResponse)
async def sentence_for_word(
    body: WordSentenceRequest,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> WordSentenceResponse:
    """A word typed in English: the word in the study language, a sentence that uses it, and
    where the learner's songs sing it."""
    language = (user.preferred_language or "").strip().lower()
    if not language:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Pick a language to study first")
    made = await sentence_builder.sentence_for(body.english.strip(), language)
    if made is None:
        return WordSentenceResponse(language=language)
    rows = await session.execute(
        select(PlaylistTrack.spotify_track_id, PlaylistTrack.name, PlaylistTrack.artists, TrackLyrics.lyrics_body)
        .join(Playlist, Playlist.id == PlaylistTrack.playlist_id)
        .join(TrackLyrics, TrackLyrics.spotify_track_id == PlaylistTrack.spotify_track_id)
        .where(
            Playlist.user_id == user.id,
            TrackLyrics.status == "found",
            func.lower(TrackLyrics.lyrics_language) == language,
        )
        .distinct(PlaylistTrack.spotify_track_id)
        .order_by(PlaylistTrack.spotify_track_id)
    )
    songs = [
        (track_id, name, ", ".join(artists or []), lyrics or "") for track_id, name, artists, lyrics in rows.all()
    ]
    places = sentence_builder.lyric_places(songs, made.forms, language)
    have = set(
        (
            await session.execute(
                select(func.lower(Flashcard.front_word)).where(
                    Flashcard.user_id == user.id, Flashcard.language == language, Flashcard.selection_type == "word"
                )
            )
        ).scalars()
    )
    words = [
        SentenceWordResponse(
            text=word.text,
            base=word.base,
            reading=word.reading,
            meaning=word.meaning,
            lyrics=[
                LyricPlaceResponse(**vars(place))
                for place in sentence_builder.lyric_places(
                    songs, [word.text, word.base], language, limit=sentence_builder.PLACES_A_WORD
                )
            ],
            has_card=word.base.lower() in have or word.text.lower() in have,
        )
        for word in made.words
    ]
    return WordSentenceResponse(
        language=language,
        word=made.word,
        reading=made.reading,
        sentence=made.sentence,
        translation=made.translation,
        romanization=made.romanization,
        lyrics=[LyricPlaceResponse(**vars(place)) for place in places],
        words=words,
    )


class SentenceCardRequest(BaseModel):
    word: str = Field(min_length=1, max_length=40)
    reading: str | None = Field(default=None, max_length=80)
    meaning: str = Field(min_length=1, max_length=400)
    # The sentence that was built and its English, which become the card's example.
    sentence: str = Field(min_length=1, max_length=400)
    translation: str = Field(default="", max_length=600)


class SentenceCardResponse(BaseModel):
    id: uuid.UUID
    # False: the learner already had a card for this word, and it was left as it is.
    created: bool


@router.post("/cards", response_model=SentenceCardResponse)
async def save_sentence_card(
    body: SentenceCardRequest,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SentenceCardResponse:
    """A card for a word of a built sentence that is in none of the learner's songs: the
    sentence is its example, where a card from a song has the line."""
    language = (user.preferred_language or "").strip().lower()
    if not language:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Pick a language to study first")
    word = body.word.strip()
    existing = await session.scalar(
        select(Flashcard)
        .where(
            Flashcard.user_id == user.id,
            Flashcard.language == language,
            Flashcard.selection_type == "word",
            func.lower(Flashcard.front_word) == word.lower(),
        )
        .limit(1)
    )
    if existing is not None:
        return SentenceCardResponse(id=existing.id, created=False)
    card = Flashcard(
        user_id=user.id,
        spotify_track_id=sentence_builder.SENTENCE_SOURCE_ID,
        selection_type="word",
        front_word=word,
        reading=body.reading.strip() if body.reading and body.reading.strip() else None,
        meaning=body.meaning.strip(),
        example_lyric=body.sentence.strip(),
        example_translation=body.translation.strip(),
        language=language,
        is_suspended=False,
        reps_completed=0,
        reps_total=2,
        track_name=sentence_builder.SENTENCE_SOURCE_NAME,
        artist_name="",
        srs_state="new",
        due_at=datetime.now(UTC),
        interval_days=0.0,
        ease_factor=2.5,
        review_count=0,
        lapse_count=0,
    )
    session.add(card)
    await session.commit()
    await session.refresh(card)
    return SentenceCardResponse(id=card.id, created=True)
