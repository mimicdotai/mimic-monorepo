import secrets
from urllib.parse import urlencode

import httpx

from app.auth.jwt import create_access_token, decode_access_token
from app.auth.redirects import validate_redirect_uri
from app.config import get_settings
from app.db.models import User

SPOTIFY_AUTH_URL = "https://accounts.spotify.com/authorize"
SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_ME_URL = "https://api.spotify.com/v1/me"
OAUTH_STATE_TTL_MINUTES = 10


def build_authorization_url(
    *,
    force_consent: bool = False,
    redirect_uri: str | None = None,
    client: str | None = None,
) -> str:
    settings = get_settings()
    extra_claims: dict[str, str] = {"nonce": secrets.token_urlsafe(16)}
    if redirect_uri is not None:
        extra_claims["redirect_uri"] = validate_redirect_uri(redirect_uri)
    if client is not None:
        extra_claims["client"] = client

    state = create_access_token(
        subject="oauth_state",
        extra_claims=extra_claims,
        expires_minutes=OAUTH_STATE_TTL_MINUTES,
    )
    params = {
        "client_id": settings.spotify_client_id,
        "response_type": "code",
        "redirect_uri": settings.spotify_redirect_uri,
        "scope": settings.spotify_scopes,
        "state": state,
    }
    if force_consent:
        params["prompt"] = "consent"
        params["show_dialog"] = "true"
    else:
        params["show_dialog"] = "false"

    return f"{SPOTIFY_AUTH_URL}?{urlencode(params)}"


def parse_oauth_state(state: str) -> dict[str, str | None]:
    payload = decode_access_token(state)
    if payload.get("sub") != "oauth_state" or not payload.get("nonce"):
        raise ValueError("Invalid OAuth state")

    redirect_uri = payload.get("redirect_uri")
    if redirect_uri is not None:
        redirect_uri = validate_redirect_uri(redirect_uri)

    client = payload.get("client")
    return {
        "redirect_uri": redirect_uri,
        "client": client,
    }


async def exchange_code_for_tokens(code: str) -> dict:
    settings = get_settings()
    async with httpx.AsyncClient() as client:
        response = await client.post(
            SPOTIFY_TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": settings.spotify_redirect_uri,
            },
            auth=(settings.spotify_client_id, settings.spotify_client_secret),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        response.raise_for_status()
        return response.json()


async def fetch_spotify_profile(access_token: str) -> dict:
    async with httpx.AsyncClient() as client:
        response = await client.get(
            SPOTIFY_ME_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        response.raise_for_status()
        return response.json()


def create_user_access_token(user: User) -> str:
    return create_access_token(
        subject=str(user.id),
        extra_claims={
            "spotify_id": user.spotify_id,
            "display_name": user.display_name,
            "email": user.email,
            "spotify_uri": user.spotify_uri,
        },
    )
