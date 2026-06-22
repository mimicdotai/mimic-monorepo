from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.encryption import decrypt_token, encrypt_token
from app.db.models import SpotifyCredential, User


async def upsert_user_from_spotify(
    session: AsyncSession,
    *,
    profile: dict,
    token_data: dict,
) -> User:
    now = datetime.now(UTC)
    expires_at = now + timedelta(seconds=token_data["expires_in"])
    scopes = token_data.get("scope", "")

    result = await session.execute(
        select(User)
        .options(selectinload(User.spotify_credentials))
        .where(User.spotify_id == profile["id"])
    )
    user = result.scalar_one_or_none()

    if user is None:
        user = User(spotify_id=profile["id"])
        session.add(user)

    user.display_name = profile.get("display_name")
    user.email = profile.get("email")
    user.spotify_uri = profile.get("uri")
    user.country = profile.get("country")
    user.product = profile.get("product")
    user.last_login_at = now

    encrypted_access = encrypt_token(token_data["access_token"])
    encrypted_refresh = encrypt_token(token_data["refresh_token"])

    if user.spotify_credentials is None:
        user.spotify_credentials = SpotifyCredential(
            access_token=encrypted_access,
            refresh_token=encrypted_refresh,
            expires_at=expires_at,
            scopes=scopes,
            revoked_at=None,
        )
    else:
        credentials = user.spotify_credentials
        credentials.access_token = encrypted_access
        credentials.refresh_token = encrypted_refresh
        credentials.expires_at = expires_at
        credentials.scopes = scopes
        credentials.revoked_at = None

    await session.commit()
    await session.refresh(user)
    return user


async def get_user_by_id(session: AsyncSession, user_id) -> User | None:
    result = await session.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()
