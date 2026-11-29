import logging
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.db.models import TrackLyrics, User
from app.db.session import get_session
from app.services.lyric_translation import (
    TARGET_LANGUAGE,
    LyricTranslationConfigError,
    LyricTranslationRateLimitError,
    get_or_generate_lyric_translation,
)
from app.services.lyrics import sync_user_lyrics, sync_user_lyrics_task
from app.services.openai_client import OpenAIError

router = APIRouter(prefix="/lyrics", tags=["lyrics"])
logger = logging.getLogger(__name__)

SYNC_REQUEST_BUDGET_SECONDS = 45.0


class LyricsResponse(BaseModel):
    spotify_track_id: str
    track_name: str
    artist_name: str
    lyrics_provider: str
    lyrics_body: str | None = None
    lyrics_language: str | None = None
    status: str
    synced_at: datetime | None = None


class LyricsSyncResponse(BaseModel):
    tracks_processed: int
    lyrics_found: int
    lyrics_missing: int
    lyrics_failed: int
    tracks_pending: int
    synced_at: str


class LyricLineTranslation(BaseModel):
    source: str
    translation: str | None = None


class LyricsTranslationResponse(BaseModel):
    spotify_track_id: str
    source_language: str | None = None
    target_language: str
    status: str
    partial: bool
    lines: list[LyricLineTranslation]
    cached: bool
    model_name: str | None = None
    created_at: datetime | None = None


@router.get("/{spotify_track_id}/translation", response_model=LyricsTranslationResponse)
async def get_track_lyrics_translation(
    spotify_track_id: str,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    """English translation of each unique lyric line, generated once per track and then cached."""
    try:
        result = await get_or_generate_lyric_translation(
            session,
            current_user.id,
            spotify_track_id=spotify_track_id.strip(),
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except LyricTranslationConfigError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except LyricTranslationRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except OpenAIError as exc:
        # Only ever answer with our own gateway codes, never the model provider's status.
        code = exc.status_code if exc.status_code in {502, 503, 504} else status.HTTP_502_BAD_GATEWAY
        raise HTTPException(status_code=code, detail=exc.message) from exc

    return LyricsTranslationResponse(
        spotify_track_id=result.spotify_track_id,
        source_language=result.source_language,
        target_language=TARGET_LANGUAGE,
        status=result.status,
        partial=result.partial,
        lines=[LyricLineTranslation(**line) for line in result.lines],
        cached=result.cached,
        model_name=result.model_name,
        created_at=result.created_at,
    )


@router.get("/{spotify_track_id}", response_model=LyricsResponse)
async def get_track_lyrics(
    spotify_track_id: str,
    session: Annotated[AsyncSession, Depends(get_session)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    result = await session.execute(
        select(TrackLyrics).where(TrackLyrics.spotify_track_id == spotify_track_id)
    )
    lyrics = result.scalar_one_or_none()
    if lyrics is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lyrics not found")
    return lyrics


@router.post("/sync", response_model=LyricsSyncResponse)
async def sync_lyrics(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    logger.info("Manual lyrics sync requested by user %s", current_user.id)
    # The app waits on this call, so it does a bounded slice; the rest stays pending
    # (see tracks_pending) and is picked up by the next sync.
    return await sync_user_lyrics(session, current_user.id, max_seconds=SYNC_REQUEST_BUDGET_SECONDS)


@router.post("/sync/background", status_code=status.HTTP_202_ACCEPTED)
async def sync_lyrics_background(
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
):
    logger.info("Background lyrics sync requested by user %s", current_user.id)
    background_tasks.add_task(sync_user_lyrics_task, current_user.id)
    return {"status": "lyrics_sync_started"}
