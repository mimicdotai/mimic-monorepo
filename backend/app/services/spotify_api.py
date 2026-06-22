import asyncio
import logging

import httpx

logger = logging.getLogger(__name__)

SPOTIFY_API_BASE = "https://api.spotify.com/v1"
LIKED_SONGS_PLAYLIST_ID = "liked-songs"

# Pause between Spotify API calls to stay under rate limits (Exportify uses ~100ms).
REQUEST_DELAY_SECONDS = 0.1
MAX_502_RETRIES = 2


def _log_endpoint(url: str) -> str:
    return url.removeprefix(SPOTIFY_API_BASE).split("?", 1)[0]


class SpotifyApiError(Exception):
    def __init__(self, *, status_code: int, message: str, url: str):
        self.status_code = status_code
        self.message = message
        self.url = url
        super().__init__(message)


async def _spotify_get(
    client: httpx.AsyncClient,
    access_token: str,
    url: str,
    *,
    params: dict | None = None,
    bad_gateway_retries: int = MAX_502_RETRIES,
) -> httpx.Response:
    await asyncio.sleep(REQUEST_DELAY_SECONDS)

    endpoint = _log_endpoint(url)
    logger.debug("Spotify GET %s", endpoint)

    response = await client.get(
        url,
        params=params,
        headers={"Authorization": f"Bearer {access_token}"},
    )

    if response.status_code == 429:
        retry_after = response.headers.get("Retry-After", "1")
        try:
            delay = float(retry_after)
        except ValueError:
            delay = 1.0
        logger.warning("Spotify rate limited on %s, retrying in %.1fs", endpoint, delay)
        await asyncio.sleep(delay)
        return await _spotify_get(
            client,
            access_token,
            url,
            params=params,
            bad_gateway_retries=bad_gateway_retries,
        )

    if response.status_code == 502 and bad_gateway_retries > 0:
        logger.warning(
            "Spotify 502 on %s, retrying (%d left)",
            endpoint,
            bad_gateway_retries,
        )
        await asyncio.sleep(MAX_502_RETRIES - bad_gateway_retries + 1)
        return await _spotify_get(
            client,
            access_token,
            url,
            params=params,
            bad_gateway_retries=bad_gateway_retries - 1,
        )

    if not response.is_error:
        logger.debug("Spotify GET %s -> %s", endpoint, response.status_code)
    return response


def _raise_for_error(response: httpx.Response) -> None:
    if response.is_error:
        logger.error(
            "Spotify GET %s -> %s: %s",
            _log_endpoint(str(response.request.url)),
            response.status_code,
            response.text[:200],
        )
        raise SpotifyApiError(
            status_code=response.status_code,
            message=response.text,
            url=str(response.request.url),
        )


async def _paginate_items(
    client: httpx.AsyncClient,
    access_token: str,
    url: str,
    *,
    params: dict | None = None,
) -> list[dict]:
    items: list[dict] = []
    next_url = url
    next_params = params
    page = 0
    endpoint = _log_endpoint(url)

    while next_url:
        page += 1
        response = await _spotify_get(client, access_token, next_url, params=next_params)
        _raise_for_error(response)
        payload = response.json()
        batch = payload["items"]
        items.extend(batch)
        logger.info("Spotify paginated %s page %d (+ %d items, %d total)", endpoint, page, len(batch), len(items))
        next_url = payload.get("next")
        next_params = None

    return items


async def fetch_me(access_token: str) -> dict:
    async with httpx.AsyncClient() as client:
        response = await _spotify_get(client, access_token, f"{SPOTIFY_API_BASE}/me")
        _raise_for_error(response)
        return response.json()


async def fetch_user_playlists(access_token: str) -> list[dict]:
    async with httpx.AsyncClient() as client:
        return await _paginate_items(
            client,
            access_token,
            f"{SPOTIFY_API_BASE}/me/playlists",
            params={"limit": 50},
        )


async def fetch_liked_songs_count(access_token: str) -> int:
    async with httpx.AsyncClient() as client:
        response = await _spotify_get(
            client,
            access_token,
            f"{SPOTIFY_API_BASE}/me/tracks",
            params={"limit": 1, "offset": 0},
        )
        _raise_for_error(response)
        return response.json()["total"]


async def build_user_playlists_with_liked_songs(
    access_token: str,
    *,
    include_liked_songs: bool,
) -> list[dict]:
    async with httpx.AsyncClient() as client:
        user_response = await _spotify_get(client, access_token, f"{SPOTIFY_API_BASE}/me")
        _raise_for_error(user_response)
        user = user_response.json()

        playlists = await _paginate_items(
            client,
            access_token,
            f"{SPOTIFY_API_BASE}/me/playlists",
            params={"limit": 50},
        )

        if not include_liked_songs:
            return playlists

        count_response = await _spotify_get(
            client,
            access_token,
            f"{SPOTIFY_API_BASE}/me/tracks",
            params={"limit": 1, "offset": 0},
        )
        _raise_for_error(count_response)
        total = count_response.json()["total"]

    liked_songs = {
        "id": LIKED_SONGS_PLAYLIST_ID,
        "name": "Liked Songs",
        "description": None,
        "uri": "spotify:collection:tracks",
        "public": False,
        "collaborative": False,
        "snapshot_id": None,
        "owner": {"id": user["id"], "display_name": user.get("display_name")},
        "images": [],
        "tracks": {
            "total": total,
            "href": f"{SPOTIFY_API_BASE}/me/tracks",
        },
    }
    return [liked_songs, *playlists]


async def fetch_playlist(access_token: str, playlist_spotify_id: str) -> dict:
    async with httpx.AsyncClient() as client:
        response = await _spotify_get(
            client,
            access_token,
            f"{SPOTIFY_API_BASE}/playlists/{playlist_spotify_id}",
        )
        _raise_for_error(response)
        return response.json()


async def fetch_track(access_token: str, track_id: str) -> dict:
    async with httpx.AsyncClient() as client:
        response = await _spotify_get(
            client,
            access_token,
            f"{SPOTIFY_API_BASE}/tracks/{track_id}",
        )
        _raise_for_error(response)
        return response.json()


async def fetch_playlist_items_by_id(access_token: str, playlist_spotify_id: str) -> list[dict]:
    """Fetch playlist items via GET /playlists/{id}/items using a user access token."""
    async with httpx.AsyncClient() as client:
        return await _paginate_items(
            client,
            access_token,
            f"{SPOTIFY_API_BASE}/playlists/{playlist_spotify_id}/items",
            params={"limit": 100, "additional_types": "track"},
        )


async def fetch_playlist_track_items(access_token: str, playlist_data: dict) -> list[dict]:
    """Fetch items for a playlist from sync (/me/playlists or synthetic Liked Songs)."""
    async with httpx.AsyncClient() as client:
        if playlist_data.get("id") == LIKED_SONGS_PLAYLIST_ID:
            return await _paginate_items(
                client,
                access_token,
                f"{SPOTIFY_API_BASE}/me/tracks",
                params={"limit": 50},
            )

        return await _paginate_items(
            client,
            access_token,
            f"{SPOTIFY_API_BASE}/playlists/{playlist_data['id']}/items",
            params={"limit": 100, "additional_types": "track"},
        )
