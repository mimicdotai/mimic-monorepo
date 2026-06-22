from datetime import UTC, datetime, timedelta

import jwt

from app.config import get_settings


def create_access_token(
    *,
    subject: str,
    extra_claims: dict | None = None,
    expires_minutes: int | None = None,
) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    ttl = expires_minutes if expires_minutes is not None else settings.jwt_expire_minutes
    payload = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(minutes=ttl),
    }
    if extra_claims:
        payload.update(extra_claims)

    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
    )
