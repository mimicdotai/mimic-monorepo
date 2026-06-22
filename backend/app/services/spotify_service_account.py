import logging
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.spotify import SPOTIFY_TOKEN_URL
from app.config import get_settings
from app.db.models import SpotifyCredential, User
from app.services.spotify_tokens import get_valid_spotify_access_token, refresh_spotify_tokens

_token_cache: dict[str, tuple[str, datetime]] = {}
logger = logging.getLogger(__name__)


async def _get_cached_access_token(cache_key: str, refresh_token: str) -> str:
    now = datetime.now(UTC)
    cached = _token_cache.get(cache_key)
    if cached and cached[1] > now:
        return cached[0]

    logger.info("Refreshing cached Spotify token (%s)", cache_key)
    token_data = await refresh_spotify_tokens(refresh_token)
    access_token = token_data["access_token"]
    _token_cache[cache_key] = (
        access_token,
        now + timedelta(seconds=token_data["expires_in"] - 60),
    )
    return access_token


async def get_service_account_access_token() -> str:
    settings = get_settings()
    if not settings.spotify_service_refresh_token:
        raise ValueError(
            "SPOTIFY_SERVICE_REFRESH_TOKEN is not configured. "
            "Log in via /auth/spotify/login?consent=true and add the refresh token to .env, "
            "or ensure at least one user has connected Spotify."
        )
    return await _get_cached_access_token(
        "service_account",
        settings.spotify_service_refresh_token,
    )


async def get_spotify_token_for_public_api(session: AsyncSession) -> str:
    settings = get_settings()
    if settings.spotify_service_refresh_token:
        logger.debug("Using service account token for public API")
        return await get_service_account_access_token()

    result = await session.execute(
        select(User.id)
        .join(SpotifyCredential, SpotifyCredential.user_id == User.id)
        .where(SpotifyCredential.revoked_at.is_(None))
        .order_by(User.last_login_at.desc().nulls_last())
        .limit(1)
    )
    user_id = result.scalar_one_or_none()
    if user_id is None:
        raise ValueError(
            "No Spotify credentials available. Log in via /auth/spotify/login?consent=true "
            "or set SPOTIFY_SERVICE_REFRESH_TOKEN in .env."
        )
    logger.debug("Using logged-in user %s token for public API", user_id)
    return await get_valid_spotify_access_token(session, user_id)
