"""Sign in with Apple, then connect Apple Music on a small web page, then back to the app."""

import json
import logging
import uuid
from datetime import UTC, datetime
from html import escape
from typing import Annotated

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Query, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.apple import (
    AppleNotConfiguredError,
    build_apple_authorization_url,
    create_connect_ticket,
    developer_token,
    exchange_apple_code,
    parse_apple_state,
    parse_connect_ticket,
)
from app.auth.deps import get_current_user
from app.auth.encryption import decrypt_token
from app.auth.exchange_codes import create_exchange_code
from app.auth.redirects import build_app_redirect, validate_redirect_uri
from app.auth.spotify import create_user_access_token
from app.config import get_settings
from app.db.models import AppleMusicCredential, User
from app.db.session import get_session
from app.services.apple_music import has_apple_music, save_music_user_token
from app.services.playlists import sync_user_playlists_task

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


class ProvidersResponse(BaseModel):
    spotify: bool = True
    apple: bool
    google: bool


@router.get("/providers", response_model=ProvidersResponse)
def sign_in_providers():
    """Which sign-in buttons the app should show."""
    settings = get_settings()
    return ProvidersResponse(apple=settings.apple_configured, google=settings.google_configured)


def _fail(redirect_uri: str | None, message: str) -> RedirectResponse:
    if redirect_uri is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)
    return RedirectResponse(
        url=build_app_redirect(redirect_uri, error="apple_sign_in_failed", error_description=message),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/apple/login")
def apple_login(redirect_uri: Annotated[str | None, Query()] = None):
    try:
        if redirect_uri is not None:
            validate_redirect_uri(redirect_uri)
        url = build_apple_authorization_url(redirect_uri=redirect_uri)
    except AppleNotConfiguredError as exc:
        return _fail(redirect_uri, str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return RedirectResponse(url=url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)


def _name_from_apple(user_json: str | None) -> str | None:
    """Apple sends the person's name once, at their very first sign-in, as a JSON form field."""
    if not user_json:
        return None
    try:
        name = (json.loads(user_json) or {}).get("name") or {}
    except (ValueError, AttributeError):
        return None
    parts = [str(name.get(key) or "").strip() for key in ("firstName", "lastName")]
    return " ".join(part for part in parts if part)[:256] or None


async def _upsert_apple_user(
    session: AsyncSession, *, apple_id: str, email: str | None, name: str | None
) -> User:
    user = await session.scalar(select(User).where(User.apple_id == apple_id))
    if user is None:
        user = User(apple_id=apple_id)
        session.add(user)
    if email:
        user.email = email
    if name:
        user.display_name = name
    elif not user.display_name:
        # Apple only sends the name at the very first sign-in, and only if the person shares
        # it. A real address gives something better than nothing; a relay address does not.
        local_part = (email or "").split("@")[0]
        relay = (email or "").endswith("@privaterelay.appleid.com")
        user.display_name = (local_part[:64] if local_part and not relay else None) or "Mimic learner"
    user.last_login_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(user)
    return user


def _finish(user: User, redirect_uri: str | None):
    """Hand the signed-in account back to the app (or, without an app, show the token)."""
    if redirect_uri:
        return RedirectResponse(
            url=build_app_redirect(redirect_uri, code=create_exchange_code(user.id)),
            status_code=status.HTTP_303_SEE_OTHER,
        )
    return {"access_token": create_user_access_token(user), "token_type": "bearer"}


@router.post("/apple/callback")
async def apple_callback(
    background_tasks: BackgroundTasks,
    session: Annotated[AsyncSession, Depends(get_session)],
    state: Annotated[str | None, Form()] = None,
    code: Annotated[str | None, Form()] = None,
    error: Annotated[str | None, Form()] = None,
    user: Annotated[str | None, Form()] = None,
):
    redirect_uri: str | None = None
    try:
        if not state:
            raise ValueError("Missing sign-in state")
        redirect_uri = parse_apple_state(state)
        if error:
            # "user_cancelled_authorize" when the person backs out of Apple's sheet.
            return _fail(redirect_uri, "Sign in with Apple was cancelled")
        if not code:
            raise ValueError("Missing Apple authorization code")
        identity = await exchange_apple_code(code)
    except AppleNotConfiguredError as exc:
        return _fail(redirect_uri, str(exc))
    except ValueError as exc:
        return _fail(redirect_uri, str(exc))
    except httpx.HTTPError as exc:
        logger.warning("Sign in with Apple failed: %s", exc)
        return _fail(redirect_uri, "Apple could not complete the sign-in")
    except Exception as exc:  # an expired or forged state token
        logger.warning("Sign in with Apple rejected: %s", exc)
        return _fail(redirect_uri, "This sign-in link has expired. Please try again.")

    account = await _upsert_apple_user(
        session, apple_id=identity["sub"], email=identity.get("email"), name=_name_from_apple(user)
    )
    logger.info("Sign in with Apple complete for user %s", account.id)

    # An account connected before Mimic kept the explicit-songs setting goes through the
    # Apple Music step once more: that step is the only place the setting can be read.
    setting_known = await session.scalar(
        select(AppleMusicCredential.explicit_allowed).where(AppleMusicCredential.user_id == account.id)
    )
    if await has_apple_music(session, account.id) and setting_known is not None:
        background_tasks.add_task(sync_user_playlists_task, account.id)
        return _finish(account, redirect_uri)

    ticket = create_connect_ticket(str(account.id), redirect_uri)
    return RedirectResponse(
        url=f"/auth/apple-music/connect?ticket={ticket}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


_CONNECT_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Connect Apple Music to Mimic</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#000;color:#fff;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
font-size:17px;line-height:1.5}
main{max-width:520px;margin:0 auto;padding:40px 24px;min-height:100vh;display:flex;flex-direction:column}
.brand{font-weight:800;font-size:22px;border:1px solid #fff;display:inline-block;padding:6px 12px;align-self:flex-start}
h1{font-size:30px;line-height:1.15;margin:40px 0 12px}
p{margin:0 0 14px;color:#bbb}
.grow{flex:1}
button{width:100%;height:56px;border:none;background:#fff;color:#000;font:inherit;font-weight:700;cursor:pointer}
button:disabled{opacity:.5}
a.skip{display:block;text-align:center;color:#888;font-weight:700;font-size:15px;padding:18px 0;text-decoration:none}
#status{min-height:48px;color:#fff;font-size:15px}
#status.error{color:#ff8a8a}
</style>
<script src="https://js-cdn.music.apple.com/musickit/v3/musickit.js" async></script>
</head>
<body>
<main>
<span class="brand">Mimic</span>
<h1>Connect Apple Music</h1>
<p>Mimic reads your playlists and library songs so you can learn from their lyrics.
It never changes your library.</p>
<p>You need an Apple Music subscription.</p>
<div class="grow"></div>
<p id="status" role="status"></p>
<button id="connect" type="button" disabled>Connect Apple Music</button>
<a class="skip" id="skip" href="__DONE_URL__">Skip for now</a>
</main>
<script>
const ticket = __TICKET__;
const doneUrl = __DONE_URL_JS__;
const button = document.getElementById("connect");
const statusLine = document.getElementById("status");
function say(text, isError) {
  statusLine.textContent = text;
  statusLine.className = isError ? "error" : "";
}
document.addEventListener("musickitloaded", async () => {
  try {
    await MusicKit.configure({ developerToken: __DEVELOPER_TOKEN__, app: { name: "Mimic", build: "1.0.0" } });
    button.disabled = false;
  } catch (error) {
    say("Apple Music could not be loaded. You can skip this step and try again later.", true);
  }
});
button.addEventListener("click", async () => {
  button.disabled = true;
  say("Waiting for Apple Music…");
  try {
    const token = await MusicKit.getInstance().authorize();
    if (!token) throw new Error("no token");
    // Apple's sign-in window says whether this account plays songs marked explicit, and the
    // player keeps that under a name ending in ".itre". Nothing is kept when Apple did not say.
    let restricted = null;
    try {
      for (let index = 0; index < localStorage.length; index += 1) {
        const name = localStorage.key(index);
        if (name && name.endsWith(".itre")) { restricted = localStorage.getItem(name) === "1"; }
      }
    } catch (error) {}
    say("Saving…");
    const response = await fetch("/auth/apple-music/token", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ticket: ticket, music_user_token: token, explicit_restricted: restricted }),
    });
    if (!response.ok) throw new Error("save failed");
    say("Connected. Returning to Mimic…");
    window.location.href = doneUrl;
  } catch (error) {
    button.disabled = false;
    say("Could not connect Apple Music. Check that you have a subscription, then try again, or skip for now.", true);
  }
});
</script>
</body>
</html>
"""


@router.get("/apple-music/connect", response_class=HTMLResponse)
def apple_music_connect_page(ticket: Annotated[str, Query()]):
    try:
        parse_connect_ticket(ticket)
        token = developer_token()
    except (ValueError, AppleNotConfiguredError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    done_url = f"/auth/apple-music/done?ticket={ticket}"
    page = (
        _CONNECT_PAGE.replace("__DONE_URL_JS__", json.dumps(done_url))
        .replace("__DONE_URL__", escape(done_url, quote=True))
        .replace("__TICKET__", json.dumps(ticket))
        .replace("__DEVELOPER_TOKEN__", json.dumps(token))
    )
    return HTMLResponse(page, headers={"Cache-Control": "no-store"})


class MusicUserTokenRequest(BaseModel):
    ticket: str
    music_user_token: str = Field(min_length=10, max_length=4000)
    # Whether the account refuses songs marked explicit; None when Apple did not say.
    explicit_restricted: bool | None = None


@router.post("/apple-music/token", status_code=status.HTTP_204_NO_CONTENT)
async def save_apple_music_token(
    body: MusicUserTokenRequest,
    background_tasks: BackgroundTasks,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    try:
        user_id, _ = parse_connect_ticket(body.ticket)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    account_id = uuid.UUID(user_id)
    if await session.scalar(select(User.id).where(User.id == account_id)) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    await save_music_user_token(
        session, account_id, body.music_user_token, explicit_restricted=body.explicit_restricted
    )
    logger.info("Apple Music connected for user %s", account_id)
    background_tasks.add_task(sync_user_playlists_task, account_id)


@router.get("/apple-music/done")
async def apple_music_done(
    ticket: Annotated[str, Query()],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    try:
        user_id, redirect_uri = parse_connect_ticket(ticket)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    account = await session.scalar(select(User).where(User.id == uuid.UUID(user_id)))
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return _finish(account, redirect_uri)


class PlayerTokensResponse(BaseModel):
    developer_token: str
    music_user_token: str
    # The account's own setting for songs marked explicit, when known.
    explicit_allowed: bool | None = None


@router.get("/apple-music/player-tokens", response_model=PlayerTokensResponse)
async def apple_music_player_tokens(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    """What the app's Apple Music player needs to play songs as the signed-in person."""
    credential = await session.scalar(
        select(AppleMusicCredential).where(AppleMusicCredential.user_id == current_user.id)
    )
    if credential is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Apple Music is not connected")
    try:
        token = developer_token()
    except AppleNotConfiguredError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    return PlayerTokensResponse(
        developer_token=token,
        music_user_token=decrypt_token(credential.music_user_token),
        explicit_allowed=credential.explicit_allowed,
    )
