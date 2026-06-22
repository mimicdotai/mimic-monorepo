from app.config import get_settings

REQUIRED_PLAYLIST_SCOPES = frozenset({"playlist-read-private", "playlist-read-collaborative"})
LIBRARY_READ_SCOPE = "user-library-read"


def required_playlist_scopes() -> set[str]:
    configured = set(get_settings().spotify_scopes.split())
    return REQUIRED_PLAYLIST_SCOPES & configured


def has_library_read_scope(granted_scopes: str) -> bool:
    granted = set(granted_scopes.split()) if granted_scopes else set()
    return LIBRARY_READ_SCOPE in granted


def missing_playlist_scopes(granted_scopes: str) -> list[str]:
    granted = set(granted_scopes.split()) if granted_scopes else set()
    return sorted(required_playlist_scopes() - granted)


def ensure_playlist_scopes(granted_scopes: str) -> None:
    missing = missing_playlist_scopes(granted_scopes)
    if missing:
        missing_list = ", ".join(missing)
        raise ValueError(
            f"Missing Spotify scopes: {missing_list}. "
            "Re-authorize at /auth/spotify/login?consent=true"
        )
