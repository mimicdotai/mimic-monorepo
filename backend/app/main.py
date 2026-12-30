import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.config import get_settings
from app.db.session import async_session_factory
from app.logging_config import setup_logging
from app.services.card_repairs import repair_dictionary_answers, repair_card_readings
from app.services.card_titles import (
    repair_homograph_meanings,
    repair_mismarked_meanings,
    repair_spelled_out_meanings,
    retitle_old_cards,
)
from app.services.lyrics_removal import clear_removed_lyrics
from app.services.song_discovery import sweep_languages
from app.routers import (
    apple,
    auth,
    card_reports,
    dictionary,
    flashcards,
    google,
    lyrics,
    playlists,
    known_words,
    practice,
    public,
    site,
    songs,
    tracks,
)

setup_logging()
logger = logging.getLogger(__name__)
logger.info(
    "Spotify OAuth callback URL: %s",
    get_settings().spotify_redirect_uri,
)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "%s %s -> %s (%.0fms)",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response


async def _retitle_old_cards() -> None:
    try:
        async with async_session_factory() as session:
            await retitle_old_cards(session)
            await repair_spelled_out_meanings(session)
            await repair_mismarked_meanings(session)
            await repair_homograph_meanings(session)
            await repair_card_readings(session)
    except Exception:  # noqa: BLE001 - the cards simply keep their titles
        logger.exception("Retitling older cards failed")


async def _repair_older_cards() -> None:
    await _retitle_old_cards()
    # Then the cards that still show the dictionary as it was read before: each is looked at
    # once, slowly, and written down.
    try:
        async with async_session_factory() as session:
            await repair_dictionary_answers(session)
    except Exception:  # noqa: BLE001 - the cards simply keep their meanings
        logger.exception("Repairing older cards' meanings failed")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Lyrics on the take-down list are cleared from what is already stored, every start.
    try:
        async with async_session_factory() as session:
            await clear_removed_lyrics(session)
    except Exception:  # noqa: BLE001 - never keep the server from starting
        logger.exception("Clearing removed lyrics failed")
    # Older cards get their dictionary form as title; in the background, as it asks a dictionary.
    retitling = asyncio.create_task(_repair_older_cards())
    sweeping = asyncio.create_task(sweep_languages())
    yield
    retitling.cancel()
    sweeping.cancel()


app = FastAPI(title="Mimic API", lifespan=lifespan)
app.add_middleware(RequestLoggingMiddleware)

app.include_router(auth.router)
app.include_router(apple.router)
app.include_router(google.router)
app.include_router(playlists.router)
app.include_router(tracks.router)
app.include_router(lyrics.router)
app.include_router(card_reports.router)
app.include_router(flashcards.router)
app.include_router(dictionary.router)
app.include_router(songs.router)
app.include_router(practice.router)
app.include_router(known_words.router)
app.include_router(public.router)
app.include_router(site.router)
app.include_router(card_reports.pages)


@app.get("/health")
def health():
    return {"status": "ok"}
