import logging
import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.encryption import decrypt_token, encrypt_token
from app.config import get_settings
from app.db.models import SpotifyCredential

SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
logger = logging.getLogger(__name__)


async def refresh_spotify_tokens(refresh_token: str) -> dict:
    settings = get_settings()
    async with httpx.AsyncClient() as client:
        response = await client.post(
            SPOTIFY_TOKEN_URL,
            data={"grant_type": "refresh_token", "refresh_token": refresh_token},
            auth=(settings.spotify_client_id, settings.spotify_client_secret),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        response.raise_for_status()
        return response.json()


async def get_valid_spotify_access_token(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> str:
    result = await session.execute(
        select(SpotifyCredential).where(SpotifyCredential.user_id == user_id)
    )
    credentials = result.scalar_one_or_none()
    if credentials is None or credentials.revoked_at is not None:
        raise ValueError("Spotify account is not connected")

    now = datetime.now(UTC)
    if credentials.expires_at > now:
        return decrypt_token(credentials.access_token)

    logger.info("Refreshing Spotify access token for user %s", user_id)
    refresh_token = decrypt_token(credentials.refresh_token)
    try:
        token_data = await refresh_spotify_tokens(refresh_token)
    except httpx.HTTPStatusError as exc:
        logger.warning("Spotify refresh token invalid for user %s", user_id)
        credentials.revoked_at = now
        await session.commit()
        raise ValueError("Spotify refresh token is invalid or revoked") from exc

    credentials.access_token = encrypt_token(token_data["access_token"])
    credentials.expires_at = now + timedelta(seconds=token_data["expires_in"])
    if new_refresh := token_data.get("refresh_token"):
        credentials.refresh_token = encrypt_token(new_refresh)
    if scope := token_data.get("scope"):
        credentials.scopes = scope

    await session.commit()
    return token_data["access_token"]
