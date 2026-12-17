"""Google sign-in (server-side web flow) with read access to the person's YouTube playlists."""

import secrets
from urllib.parse import urlencode

import httpx

from app.auth.jwt import create_access_token, decode_access_token
from app.auth.redirects import validate_redirect_uri
from app.config import Settings, get_settings

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
# Identity, plus read-only access to YouTube (playlists and liked songs). Nothing can be changed.
GOOGLE_SCOPES = "openid email profile https://www.googleapis.com/auth/youtube.readonly"
YOUTUBE_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
# Asked for only when a learner chooses to save a playlist made in Mimic to YouTube Music.
YOUTUBE_WRITE_SCOPE = "https://www.googleapis.com/auth/youtube"

OAUTH_STATE_SUBJECT = "google_oauth_state"
OAUTH_STATE_TTL_MINUTES = 10


class GoogleNotConfiguredError(RuntimeError):
    pass


def _require(settings: Settings) -> Settings:
    if not settings.google_configured:
        raise GoogleNotConfiguredError("Google sign-in is not set up on this server")
    return settings


def google_callback_url(settings: Settings) -> str:
    base = (settings.public_api_url or "http://127.0.0.1:8000").rstrip("/")
    return f"{base}/auth/google/callback"


def build_google_authorization_url(
    *, redirect_uri: str | None = None, playlist_access_for: str | None = None, login_hint: str | None = None
) -> str:
    """Google's sign-in page. With playlist_access_for (a user id) it also asks to add playlists."""
    settings = _require(get_settings())
    extra_claims: dict[str, str] = {"nonce": secrets.token_urlsafe(16)}
    if redirect_uri is not None:
        extra_claims["redirect_uri"] = validate_redirect_uri(redirect_uri)
    if playlist_access_for is not None:
        extra_claims["playlist_access_for"] = playlist_access_for
    state = create_access_token(
        subject=OAUTH_STATE_SUBJECT,
        extra_claims=extra_claims,
        expires_minutes=OAUTH_STATE_TTL_MINUTES,
    )
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": google_callback_url(settings),
        "response_type": "code",
        "scope": f"{GOOGLE_SCOPES} {YOUTUBE_WRITE_SCOPE}" if playlist_access_for else GOOGLE_SCOPES,
        # "offline" plus "consent" makes Google hand out a refresh token every time, so the
        # playlists can be re-read later without asking the person to sign in again.
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    if login_hint:
        params["login_hint"] = login_hint
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def playlist_access_user_id(state: str) -> str | None:
    """Whose request to add playlists this sign-in answers, if it is one."""
    return decode_access_token(state).get("playlist_access_for")


def parse_google_state(state: str) -> str | None:
    """The app address to return to that was sealed into the login request, if any."""
    payload = decode_access_token(state)
    if payload.get("sub") != OAUTH_STATE_SUBJECT or not payload.get("nonce"):
        raise ValueError("Invalid sign-in state")
    redirect_uri = payload.get("redirect_uri")
    return validate_redirect_uri(redirect_uri) if redirect_uri is not None else None


async def exchange_google_code(code: str) -> dict:
    """Trade a login code for Google's tokens: access_token, expires_in, refresh_token, scope."""
    settings = _require(get_settings())
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": google_callback_url(settings),
            },
        )
        response.raise_for_status()
        return response.json()


async def refresh_google_tokens(refresh_token: str) -> dict:
    settings = _require(get_settings())
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        response.raise_for_status()
        return response.json()


async def fetch_google_profile(access_token: str) -> dict:
    """Who signed in: {"sub", "email", "name", ...}, asked from Google directly."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        response.raise_for_status()
        profile = response.json()
    if not profile.get("sub"):
        raise ValueError("Google did not say who signed in")
    return profile


def granted_youtube_access(token_data: dict) -> bool:
    """Whether the person left the YouTube box ticked on Google's consent screen."""
    scopes = (token_data.get("scope") or "").split()
    return YOUTUBE_SCOPE in scopes or YOUTUBE_WRITE_SCOPE in scopes


def granted_playlist_access(token_data: dict) -> bool:
    return YOUTUBE_WRITE_SCOPE in (token_data.get("scope") or "").split()
