"""Sign in with Apple (web flow) and the tokens Apple Music needs.

One key from the Apple Developer account signs two kinds of token:
- the Sign in with Apple "client secret", sent when trading a login code for an identity;
- the MusicKit developer token, sent with every Apple Music API request.
"""

import re
import secrets
import time
from urllib.parse import urlencode

import httpx
import jwt

from app.auth.jwt import create_access_token, decode_access_token
from app.auth.redirects import validate_redirect_uri
from app.config import Settings, get_settings

APPLE_ISSUER = "https://appleid.apple.com"
APPLE_AUTH_URL = f"{APPLE_ISSUER}/auth/authorize"
APPLE_TOKEN_URL = f"{APPLE_ISSUER}/auth/token"
APPLE_KEYS_URL = f"{APPLE_ISSUER}/auth/keys"

OAUTH_STATE_SUBJECT = "apple_oauth_state"
OAUTH_STATE_TTL_MINUTES = 10
CONNECT_TICKET_SUBJECT = "apple_music_connect"
CONNECT_TICKET_TTL_MINUTES = 30

# Apple allows up to six months; a day keeps a leaked page source short-lived.
DEVELOPER_TOKEN_TTL_SECONDS = 24 * 60 * 60
CLIENT_SECRET_TTL_SECONDS = 10 * 60

_developer_token: tuple[str, float] | None = None


class AppleNotConfiguredError(RuntimeError):
    pass


def _require(settings: Settings) -> Settings:
    if not settings.apple_configured:
        raise AppleNotConfiguredError("Apple sign-in is not set up on this server")
    return settings


_PEM_BEGIN = "-----BEGIN PRIVATE KEY-----"
_PEM_END = "-----END PRIVATE KEY-----"


def _private_key(settings: Settings) -> str:
    """The .p8 key as a well-formed PEM, however the hosting dashboard stored it.

    Pasting a multi-line secret into a settings form often turns its line breaks into
    spaces or literal "\\n", wraps it in quotes, or loses the BEGIN/END lines. Only the
    base64 body matters, so it is taken out and framed again.
    """
    raw = (settings.apple_private_key or "").replace("\\n", "\n").strip().strip("\"'")
    body = re.sub(r"-----[A-Z ]+-----", "", raw)
    body = re.sub(r"[^A-Za-z0-9+/=]", "", body)
    if not body:
        raise AppleNotConfiguredError("The Apple private key on the server is empty")
    lines = [body[start : start + 64] for start in range(0, len(body), 64)]
    return "\n".join([_PEM_BEGIN, *lines, _PEM_END]) + "\n"


def _sign(settings: Settings, claims: dict) -> str:
    try:
        return jwt.encode(
            claims,
            _private_key(settings),
            algorithm="ES256",
            headers={"kid": settings.apple_key_id},
        )
    except (ValueError, TypeError, jwt.PyJWTError) as exc:
        # Never echo key material; say what to fix instead.
        raise AppleNotConfiguredError(
            "The Apple private key on the server could not be read. "
            "Paste the whole .p8 file into APPLE_PRIVATE_KEY again."
        ) from exc


def developer_token() -> str:
    """The MusicKit developer token, reused until it is close to expiring."""
    global _developer_token
    settings = _require(get_settings())
    now = time.time()
    if _developer_token is not None and _developer_token[1] - now > 60 * 60:
        return _developer_token[0]
    expires = now + DEVELOPER_TOKEN_TTL_SECONDS
    token = _sign(settings, {"iss": settings.apple_team_id, "iat": int(now), "exp": int(expires)})
    _developer_token = (token, expires)
    return token


def _client_secret(settings: Settings) -> str:
    now = int(time.time())
    return _sign(
        settings,
        {
            "iss": settings.apple_team_id,
            "iat": now,
            "exp": now + CLIENT_SECRET_TTL_SECONDS,
            "aud": APPLE_ISSUER,
            "sub": settings.apple_services_id,
        },
    )


def apple_callback_url(settings: Settings) -> str:
    base = (settings.public_api_url or "http://127.0.0.1:8000").rstrip("/")
    return f"{base}/auth/apple/callback"


def build_apple_authorization_url(*, redirect_uri: str | None = None) -> str:
    settings = _require(get_settings())
    extra_claims: dict[str, str] = {"nonce": secrets.token_urlsafe(16)}
    if redirect_uri is not None:
        extra_claims["redirect_uri"] = validate_redirect_uri(redirect_uri)
    state = create_access_token(
        subject=OAUTH_STATE_SUBJECT,
        extra_claims=extra_claims,
        expires_minutes=OAUTH_STATE_TTL_MINUTES,
    )
    params = {
        "client_id": settings.apple_services_id,
        "redirect_uri": apple_callback_url(settings),
        "response_type": "code",
        # Asking for the name or email makes Apple answer with a form POST.
        "response_mode": "form_post",
        "scope": "name email",
        "state": state,
    }
    return f"{APPLE_AUTH_URL}?{urlencode(params)}"


def parse_apple_state(state: str) -> str | None:
    """The app address to return to that was sealed into the login request, if any."""
    payload = decode_access_token(state)
    if payload.get("sub") != OAUTH_STATE_SUBJECT or not payload.get("nonce"):
        raise ValueError("Invalid sign-in state")
    redirect_uri = payload.get("redirect_uri")
    return validate_redirect_uri(redirect_uri) if redirect_uri is not None else None


_TOKEN_ERRORS = {
    "invalid_client": (
        "Apple did not accept the server's key (invalid_client). Check that APPLE_TEAM_ID, "
        "APPLE_KEY_ID and APPLE_SERVICES_ID are exact, and that the key has Sign in with Apple "
        "enabled for the Mimic App ID."
    ),
    "invalid_grant": (
        "Apple did not accept the sign-in code (invalid_grant). The Return URL of the Services "
        "ID must be exactly the server's /auth/apple/callback address, and the Services ID must "
        "be the one in APPLE_SERVICES_ID."
    ),
}


def _token_error_message(response: httpx.Response) -> str:
    """Apple's reason for refusing the code exchange, in words that say what to check."""
    try:
        code = str(response.json().get("error") or "")
    except ValueError:
        code = ""
    return _TOKEN_ERRORS.get(code) or (
        f"Apple could not complete the sign-in ({code or response.status_code})."
    )


async def exchange_apple_code(code: str) -> dict:
    """Trade a Sign in with Apple code for the verified identity: {"sub", "email"}."""
    settings = _require(get_settings())
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            APPLE_TOKEN_URL,
            data={
                "client_id": settings.apple_services_id,
                "client_secret": _client_secret(settings),
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": apple_callback_url(settings),
            },
        )
        if response.is_error:
            raise ValueError(_token_error_message(response))
        id_token = response.json().get("id_token")
        if not id_token:
            raise ValueError("Apple did not return an identity")
        keys = await client.get(APPLE_KEYS_URL)
        keys.raise_for_status()

    key_id = jwt.get_unverified_header(id_token).get("kid")
    matching = [key for key in keys.json().get("keys", []) if key.get("kid") == key_id]
    if not matching:
        raise ValueError("Apple identity was signed with an unknown key")
    try:
        claims = jwt.decode(
            id_token,
            jwt.PyJWK(matching[0]).key,
            algorithms=["RS256"],
            audience=settings.apple_services_id,
            issuer=APPLE_ISSUER,
        )
    except jwt.PyJWTError as exc:
        raise ValueError("Apple identity could not be verified") from exc
    if not claims.get("sub"):
        raise ValueError("Apple identity has no user id")
    return {"sub": claims["sub"], "email": claims.get("email")}


def create_connect_ticket(user_id: str, redirect_uri: str | None) -> str:
    """A short-lived pass for the "Connect Apple Music" page that follows sign-in."""
    extra_claims: dict[str, str] = {"uid": user_id}
    if redirect_uri is not None:
        extra_claims["redirect_uri"] = redirect_uri
    return create_access_token(
        subject=CONNECT_TICKET_SUBJECT,
        extra_claims=extra_claims,
        expires_minutes=CONNECT_TICKET_TTL_MINUTES,
    )


def parse_connect_ticket(ticket: str) -> tuple[str, str | None]:
    try:
        payload = decode_access_token(ticket)
    except jwt.PyJWTError as exc:
        raise ValueError("This sign-in link has expired. Please start again.") from exc
    if payload.get("sub") != CONNECT_TICKET_SUBJECT or not payload.get("uid"):
        raise ValueError("Invalid sign-in link")
    redirect_uri = payload.get("redirect_uri")
    return payload["uid"], validate_redirect_uri(redirect_uri) if redirect_uri else None
