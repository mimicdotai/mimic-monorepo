import asyncio
import logging

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

MUSIXMATCH_API_BASE = "https://api.musixmatch.com/ws/1.1"
REQUEST_DELAY_SECONDS = 0.2
MAX_RETRIES = 2


class MusixmatchApiError(Exception):
    def __init__(self, *, status_code: int, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(message)


def _api_key() -> str:
    api_key = get_settings().musixmatch_api_key
    if not api_key:
        raise ValueError("MUSIXMATCH_API_KEY is not configured")
    return api_key


def _header_status(payload: dict) -> int:
    return payload.get("message", {}).get("header", {}).get("status_code", 0)


async def _musixmatch_get(
    client: httpx.AsyncClient,
    endpoint: str,
    *,
    params: dict | None = None,
    retries: int = MAX_RETRIES,
) -> dict:
    await asyncio.sleep(REQUEST_DELAY_SECONDS)

    query = {"apikey": _api_key(), **(params or {})}
    url = f"{MUSIXMATCH_API_BASE}/{endpoint}"
    logger.debug("Musixmatch GET %s", endpoint)

    response = await client.get(url, params=query)
    if response.is_error:
        raise MusixmatchApiError(
            status_code=response.status_code,
            message=response.text,
        )

    payload = response.json()
    status_code = _header_status(payload)

    if status_code == 429 and retries > 0:
        logger.warning("Musixmatch rate limited on %s, retrying", endpoint)
        await asyncio.sleep(2)
        return await _musixmatch_get(client, endpoint, params=params, retries=retries - 1)

    if status_code == 401:
        raise MusixmatchApiError(status_code=401, message="Invalid Musixmatch API key")

    if status_code == 403:
        raise MusixmatchApiError(status_code=403, message="Musixmatch API quota exceeded")

    if status_code not in {200, 404}:
        raise MusixmatchApiError(
            status_code=status_code,
            message=payload.get("message", {}).get("header", {}).get("hint", "Musixmatch API error"),
        )

    return payload


async def search_track(track_name: str, artist_name: str) -> dict | None:
    async with httpx.AsyncClient() as client:
        payload = await _musixmatch_get(
            client,
            "track.search",
            params={
                "q_track": track_name,
                "q_artist": artist_name,
                "f_has_lyrics": 1,
                "page_size": 1,
            },
        )

    tracks = payload.get("message", {}).get("body", {}).get("track_list") or []
    if not tracks:
        return None
    return tracks[0].get("track")


async def get_track_lyrics(musixmatch_track_id: int) -> dict | None:
    async with httpx.AsyncClient() as client:
        payload = await _musixmatch_get(
            client,
            "track.lyrics.get",
            params={"track_id": musixmatch_track_id},
        )

    body = payload.get("message", {}).get("body") or {}
    return body.get("lyrics")
