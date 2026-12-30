"""Words a learner knows already: marked in the lyrics, without a card."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.db.models import KnownWord, User
from app.db.session import get_session
from app.services.word_types import word_key

router = APIRouter(prefix="/known-words", tags=["known-words"])


class KnownWordsResponse(BaseModel):
    language: str
    words: list[str]


class MarkKnownRequest(BaseModel):
    word: str = Field(min_length=1, max_length=128)
    base_form: str | None = Field(default=None, max_length=128)
    language: str | None = Field(default=None, max_length=16)


def _language(user: User, given: str | None) -> str:
    language = (given or user.preferred_language or "").strip().lower()
    if not language:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Pick a language to study first")
    return language


@router.get("", response_model=KnownWordsResponse)
async def known_words(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    language: Annotated[str | None, Query(max_length=16)] = None,
):
    """The words the learner marked as known in a language, as they were sung."""
    chosen = _language(current_user, language)
    rows = await session.scalars(
        select(KnownWord.word)
        .where(KnownWord.user_id == current_user.id, KnownWord.language == chosen)
        .order_by(KnownWord.word)
    )
    return KnownWordsResponse(language=chosen, words=list(rows.all()))


@router.post("", status_code=status.HTTP_204_NO_CONTENT)
async def mark_known(
    body: MarkKnownRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    """Mark a word as known. Marking it twice changes nothing."""
    word = word_key(body.word.strip())
    if not word:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="That is not a word")
    base_form = (body.base_form or "").strip() or None
    await session.execute(
        insert(KnownWord)
        .values(
            user_id=current_user.id,
            language=_language(current_user, body.language),
            word=word,
            base_form=base_form if base_form != word else None,
        )
        .on_conflict_do_nothing()
    )
    await session.commit()


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def unmark_known(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    word: Annotated[str, Query(min_length=1, max_length=128)],
    language: Annotated[str | None, Query(max_length=16)] = None,
):
    """Take the mark off a word."""
    await session.execute(
        delete(KnownWord).where(
            KnownWord.user_id == current_user.id,
            KnownWord.language == _language(current_user, language),
            KnownWord.word == word_key(word.strip()),
        )
    )
    await session.commit()
