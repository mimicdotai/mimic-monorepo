"""Practice made from the learner's own vocabulary."""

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
    english: str = Field(min_length=1, max_length=60)


class LyricPlaceResponse(BaseModel):
    spotify_track_id: str
    track_name: str
    artist_name: str
    line: str
    found: str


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
    return WordSentenceResponse(
        language=language,
        word=made.word,
        reading=made.reading,
        sentence=made.sentence,
        translation=made.translation,
        romanization=made.romanization,
        lyrics=[LyricPlaceResponse(**vars(place)) for place in places],
    )
