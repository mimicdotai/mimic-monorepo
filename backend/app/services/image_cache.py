from dataclasses import dataclass
from datetime import UTC, datetime, timedelta


@dataclass
class CachedImage:
    source_url: str
    media_type: str
    data: bytes | None
    expires_at: datetime


_store: dict[str, CachedImage] = {}


def _purge_expired(now: datetime) -> None:
    expired = [key for key, entry in _store.items() if entry.expires_at <= now]
    for key in expired:
        _store.pop(key, None)


def get_cached_image(key: str) -> CachedImage | None:
    now = datetime.now(UTC)
    _purge_expired(now)
    entry = _store.get(key)
    if entry is None or entry.expires_at <= now:
        _store.pop(key, None)
        return None
    return entry


def store_cached_image(
    key: str,
    *,
    source_url: str,
    media_type: str,
    data: bytes | None,
    ttl_seconds: int,
) -> CachedImage:
    now = datetime.now(UTC)
    _purge_expired(now)
    entry = CachedImage(
        source_url=source_url,
        media_type=media_type,
        data=data,
        expires_at=now + timedelta(seconds=ttl_seconds),
    )
    _store[key] = entry
    return entry


def update_cached_image_data(key: str, data: bytes) -> None:
    entry = _store.get(key)
    if entry is not None:
        entry.data = data
