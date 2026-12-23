"""Practice made from the learner's own vocabulary."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.db.models import Flashcard, User
from app.db.session import get_session
from app.services import sentence_builder

router = APIRouter(prefix="/practice", tags=["practice"])


class SentenceWord(BaseModel):
    word: str
    meaning: str


class PracticeSentence(BaseModel):
    # The sentence cut into words, in the right order; the app shuffles them.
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
    """New sentences made from the words the learner has saved, each cut into pieces to order."""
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
