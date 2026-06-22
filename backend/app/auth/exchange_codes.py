import secrets
import uuid
from datetime import UTC, datetime, timedelta

EXCHANGE_CODE_TTL = timedelta(minutes=5)

_codes: dict[str, tuple[uuid.UUID, datetime]] = {}


def _cleanup_expired() -> None:
    now = datetime.now(UTC)
    expired = [code for code, (_, expires_at) in _codes.items() if expires_at <= now]
    for code in expired:
        _codes.pop(code, None)


def create_exchange_code(user_id: uuid.UUID) -> str:
    _cleanup_expired()
    code = secrets.token_urlsafe(32)
    _codes[code] = (user_id, datetime.now(UTC) + EXCHANGE_CODE_TTL)
    return code


def consume_exchange_code(code: str) -> uuid.UUID:
    _cleanup_expired()
    entry = _codes.pop(code, None)
    if entry is None:
        raise ValueError("Invalid or expired exchange code")

    user_id, expires_at = entry
    if datetime.now(UTC) > expires_at:
        raise ValueError("Invalid or expired exchange code")
    return user_id
