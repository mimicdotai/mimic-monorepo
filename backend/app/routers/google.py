"""Sign in with Google and bring in the person's YouTube Music playlists."""

import logging
from datetime import UTC, datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pydantic import BaseModel

from app.auth.deps import get_current_user
from app.auth.exchange_codes import create_exchange_code
from app.auth.google import (
    GoogleNotConfiguredError,
    build_google_authorization_url,
    exchange_google_code,
    fetch_google_profile,
    granted_playlist_access,
    granted_youtube_access,
    parse_google_state,
    playlist_access_user_id,
)
from app.auth.redirects import build_app_redirect, validate_redirect_uri
from app.auth.spotify import create_user_access_token
from app.db.models import User
from app.db.session import get_session
from app.services.playlists import sync_user_playlists_task
from app.services.youtube_music import save_google_tokens

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


def _fail(redirect_uri: str | None, message: str) -> RedirectResponse:
    if redirect_uri is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)
    return RedirectResponse(
        url=build_app_redirect(redirect_uri, error="google_sign_in_failed", error_description=message),
        status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    )


@router.get("/google/login")
def google_login(redirect_uri: Annotated[str | None, Query()] = None):
    try:
        if redirect_uri is not None:
            validate_redirect_uri(redirect_uri)
        url = build_google_authorization_url(redirect_uri=redirect_uri)
    except GoogleNotConfiguredError as exc:
        return _fail(redirect_uri, str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return RedirectResponse(url=url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)


class PlaylistAccessResponse(BaseModel):
    url: str


@router.get("/google/playlist-access", response_model=PlaylistAccessResponse)
def google_playlist_access(
    current_user: Annotated[User, Depends(get_current_user)],
    redirect_uri: Annotated[str, Query()],
):
    """Where to send a signed-in learner so Google lets Mimic add playlists to YouTube Music."""
    if not current_user.google_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This account does not use Google")
    try:
        url = build_google_authorization_url(
            redirect_uri=redirect_uri,
            playlist_access_for=str(current_user.id),
            login_hint=current_user.email,
        )
    except (GoogleNotConfiguredError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return PlaylistAccessResponse(url=url)


async def _upsert_google_user(session: AsyncSession, profile: dict) -> User:
    user = await session.scalar(select(User).where(User.google_id == profile["sub"]))
    if user is None:
        user = User(google_id=profile["sub"])
        session.add(user)
    user.email = profile.get("email") or user.email
    user.display_name = (profile.get("name") or user.display_name or "")[:256] or None
    user.last_login_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(user)
    return user


@router.get("/google/callback")
async def google_callback(
    background_tasks: BackgroundTasks,
    session: Annotated[AsyncSession, Depends(get_session)],
    state: Annotated[str | None, Query()] = None,
    code: Annotated[str | None, Query()] = None,
    error: Annotated[str | None, Query()] = None,
):
    redirect_uri: str | None = None
    try:
        if not state:
            raise ValueError("Missing sign-in state")
        redirect_uri = parse_google_state(state)
        if error:
            return _fail(redirect_uri, "Google sign-in was cancelled")
        if not code:
            raise ValueError("Missing Google authorization code")
        token_data = await exchange_google_code(code)
        profile = await fetch_google_profile(token_data["access_token"])
    except GoogleNotConfiguredError as exc:
        return _fail(redirect_uri, str(exc))
    except ValueError as exc:
        return _fail(redirect_uri, str(exc))
    except httpx.HTTPError as exc:
        logger.warning("Google sign-in failed: %s", exc)
        return _fail(redirect_uri, "Google could not complete the sign-in")
    except Exception as exc:  # an expired or forged state token
        logger.warning("Google sign-in rejected: %s", exc)
        return _fail(redirect_uri, "This sign-in link has expired. Please try again.")

    access_for = playlist_access_user_id(state)
    if access_for is not None:
        # A signed-in learner asked to let Mimic add playlists; nobody is signed in or out here.
        account = await session.scalar(select(User).where(User.google_id == profile["sub"]))
        if account is None or str(account.id) != access_for:
            return _fail(redirect_uri, "Please choose the same Google account you use in Mimic.")
        if not granted_playlist_access(token_data):
            return _fail(redirect_uri, "Mimic was not allowed to add playlists. Nothing was changed.")
        await save_google_tokens(session, account.id, token_data)
        logger.info("Google playlist access granted for user %s", account.id)
        if redirect_uri:
            return RedirectResponse(
                url=build_app_redirect(redirect_uri, playlists="granted"),
                status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            )
        return {"playlists": "granted"}

    if not granted_youtube_access(token_data):
        # Google lets people untick single permissions; without this one there are no songs.
        return _fail(
            redirect_uri,
            "Mimic needs to see your YouTube playlists. Sign in again and keep the YouTube box ticked.",
        )

    account = await _upsert_google_user(session, profile)
    await save_google_tokens(session, account.id, token_data)
    logger.info("Google sign-in complete for user %s", account.id)
    background_tasks.add_task(sync_user_playlists_task, account.id)

    if redirect_uri:
        return RedirectResponse(
            url=build_app_redirect(redirect_uri, code=create_exchange_code(account.id)),
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
        )
    return {"access_token": create_user_access_token(account), "token_type": "bearer"}
