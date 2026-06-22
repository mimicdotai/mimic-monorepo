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
from app.services.lyrics import sync_user_lyrics, sync_user_lyrics_task
from app.services.musixmatch_api import MusixmatchApiError

router = APIRouter(prefix="/lyrics", tags=["lyrics"])
logger = logging.getLogger(__name__)


class LyricsResponse(BaseModel):
    spotify_track_id: str
    track_name: str
    artist_name: str
    musixmatch_track_id: int | None = None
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
    try:
        logger.info("Manual lyrics sync requested by user %s", current_user.id)
        return await sync_user_lyrics(session, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except MusixmatchApiError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Musixmatch request failed: {exc.message}",
        )


@router.post("/sync/background", status_code=status.HTTP_202_ACCEPTED)
async def sync_lyrics_background(
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
):
    logger.info("Background lyrics sync requested by user %s", current_user.id)
    background_tasks.add_task(sync_user_lyrics_task, current_user.id)
    return {"status": "lyrics_sync_started"}
