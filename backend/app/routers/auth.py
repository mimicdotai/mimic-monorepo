import logging
import uuid
from datetime import datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.data.supported_languages import SUPPORTED_LANGUAGES, validate_language_code
from app.auth.exchange_codes import consume_exchange_code, create_exchange_code
from app.auth.redirects import build_app_redirect, validate_redirect_uri
from app.auth.spotify import (
    build_authorization_url,
    create_user_access_token,
    exchange_code_for_tokens,
    fetch_spotify_profile,
    parse_oauth_state,
)
from app.db.models import User
from app.db.session import get_session
from app.services.playlists import sync_user_playlists_task
from app.services.users import upsert_user_from_spotify

from typing import Literal  # noqa: E402

from pydantic import Field  # noqa: E402
from sqlalchemy import delete  # noqa: E402

from app.db.models import Feedback  # noqa: E402
from app.services.card_reports import unlink_account  # noqa: E402
from app.services.flashcard_settings import FlashcardSettings, load_settings  # noqa: E402

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ExchangeRequest(BaseModel):
    code: str


class UserResponse(BaseModel):
    id: uuid.UUID
    spotify_id: str | None = None
    # "spotify", "apple_music" or "youtube_music": which service the account signs in with.
    music_service: str = "spotify"
    display_name: str | None = None
    email: str | None = None
    spotify_uri: str | None = None
    country: str | None = None
    product: str | None = None
    preferred_language: str | None = None
    # When the account was made: the app shows its tutorials to new accounts only.
    created_at: datetime | None = None


class LanguagePreferenceResponse(BaseModel):
    language: str | None = None
    language_name: str | None = None


class UpdateLanguagePreferenceRequest(BaseModel):
    language: str


def _redirect_or_raise(
    redirect_uri: str | None,
    *,
    error: str,
    error_description: str | None = None,
) -> RedirectResponse:
    if redirect_uri is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error_description or error,
        )
    return RedirectResponse(
        url=build_app_redirect(
            redirect_uri,
            error=error,
            error_description=error_description,
        ),
        status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    )


@router.get("/spotify/login")
def spotify_login(
    consent: Annotated[bool, Query()] = False,
    redirect_uri: Annotated[str | None, Query()] = None,
    client: Annotated[str | None, Query()] = None,
):
    if redirect_uri is not None:
        try:
            validate_redirect_uri(redirect_uri)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    logger.info(
        "Spotify login redirect (consent=%s, client=%s, redirect_uri=%s)",
        consent,
        client,
        redirect_uri,
    )
    authorization_url = build_authorization_url(
        force_consent=consent,
        redirect_uri=redirect_uri,
        client=client,
    )
    return RedirectResponse(url=authorization_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)


@router.get("/spotify/callback")
async def spotify_callback(
    background_tasks: BackgroundTasks,
    session: Annotated[AsyncSession, Depends(get_session)],
    state: Annotated[str | None, Query()] = None,
    code: Annotated[str | None, Query()] = None,
    error: Annotated[str | None, Query()] = None,
    error_description: Annotated[str | None, Query()] = None,
):
    oauth_context: dict[str, str | None] = {"redirect_uri": None, "client": None}

    try:
        if not state:
            raise ValueError("Missing OAuth state")

        oauth_context = parse_oauth_state(state)
        redirect_uri = oauth_context.get("redirect_uri")

        if error:
            logger.warning("Spotify OAuth denied: %s (%s)", error, error_description)
            return _redirect_or_raise(
                redirect_uri,
                error=error,
                error_description=error_description,
            )

        if not code:
            raise ValueError("Missing Spotify authorization code")

        token_data = await exchange_code_for_tokens(code)
        profile = await fetch_spotify_profile(token_data["access_token"])
        user = await upsert_user_from_spotify(session, profile=profile, token_data=token_data)
        logger.info("Spotify OAuth complete for user %s (%s)", user.id, user.spotify_id)

        background_tasks.add_task(sync_user_playlists_task, user.id)
        logger.info("Queued background playlist sync for user %s", user.id)

        if redirect_uri:
            exchange_code = create_exchange_code(user.id)
            logger.info("Redirecting mobile client to %s", redirect_uri)
            return RedirectResponse(
                url=build_app_redirect(redirect_uri, code=exchange_code),
                status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            )

        access_token = create_user_access_token(user)
        return TokenResponse(access_token=access_token)
    except ValueError as exc:
        return _redirect_or_raise(
            oauth_context.get("redirect_uri"),
            error="invalid_request",
            error_description=str(exc),
        )
    except httpx.HTTPStatusError as exc:
        return _redirect_or_raise(
            oauth_context.get("redirect_uri"),
            error="server_error",
            error_description=f"Spotify request failed: {exc.response.text}",
        )


@router.post("/exchange", response_model=TokenResponse)
async def exchange_auth_code(
    body: ExchangeRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
):
    try:
        user_id = consume_exchange_code(body.code)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    logger.info("Exchange code redeemed for user %s", user.id)
    return TokenResponse(access_token=create_user_access_token(user))


def _language_name(code: str | None) -> str | None:
    if code is None:
        return None
    for lang in SUPPORTED_LANGUAGES:
        if lang.code == code:
            return lang.name
    return None


@router.get("/me", response_model=UserResponse)
async def read_current_user(current_user: Annotated[User, Depends(get_current_user)]):
    return UserResponse(
        created_at=current_user.created_at,
        id=current_user.id,
        spotify_id=current_user.spotify_id,
        music_service=current_user.music_service,
        display_name=current_user.display_name,
        email=current_user.email,
        spotify_uri=current_user.spotify_uri,
        country=current_user.country,
        product=current_user.product,
        preferred_language=current_user.preferred_language,
    )


@router.get("/me/flashcard-settings", response_model=FlashcardSettings)
async def get_flashcard_settings(current_user: Annotated[User, Depends(get_current_user)]):
    return load_settings(current_user.flashcard_settings)


@router.put("/me/flashcard-settings", response_model=FlashcardSettings)
async def update_flashcard_settings(
    body: FlashcardSettings,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    # An app from before decks had their own limits sends none: keep the ones stored.
    if "deck_new_per_day" not in body.model_fields_set:
        body.deck_new_per_day = load_settings(current_user.flashcard_settings).deck_new_per_day
    current_user.flashcard_settings = body.model_dump()
    await session.commit()
    return body


class DeleteAccountRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=64)
    details: str = Field(default="", max_length=300)


@router.post("/me/delete", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    body: DeleteAccountRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    """Permanently delete the account with its playlists, flashcards and review history."""
    user_id = current_user.id
    if body.reason or body.details.strip():
        # The reason is kept without any link to who gave it.
        session.add(
            Feedback(source="account_deleted", category=body.reason, message=body.details.strip())
        )
    # What the user said about a card stays as a word's fault to fix, without the account.
    await unlink_account(session, user_id)
    # Everything that belongs to the user is removed with it by the database.
    await session.execute(delete(User).where(User.id == user_id))
    await session.commit()
    logger.info("Deleted account %s", user_id)


class FeedbackRequest(BaseModel):
    category: Literal["bug", "idea", "song_request", "other"] | None = None
    rating: Literal["again", "hard", "good", "easy"] | None = None
    message: str = Field(default="", max_length=500)


@router.post("/me/feedback", status_code=status.HTTP_204_NO_CONTENT)
async def send_feedback(
    body: FeedbackRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    if not (body.category or body.rating or body.message.strip()):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Feedback is empty")
    session.add(
        Feedback(
            user_id=current_user.id,
            source="feedback",
            category=body.category,
            rating=body.rating,
            message=body.message.strip(),
        )
    )
    await session.commit()


@router.get("/me/language", response_model=LanguagePreferenceResponse)
async def get_language_preference(current_user: Annotated[User, Depends(get_current_user)]):
    return LanguagePreferenceResponse(
        language=current_user.preferred_language,
        language_name=_language_name(current_user.preferred_language),
    )


@router.put("/me/language", response_model=LanguagePreferenceResponse)
async def update_language_preference(
    body: UpdateLanguagePreferenceRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
):
    try:
        language = validate_language_code(body.language)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    current_user.preferred_language = language
    await session.commit()
    await session.refresh(current_user)

    logger.info("Updated language preference for user %s to %s", current_user.id, language)
    return LanguagePreferenceResponse(
        language=current_user.preferred_language,
        language_name=_language_name(current_user.preferred_language),
    )
