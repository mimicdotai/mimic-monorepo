"""LYRIC_TRANSLATION=false: nothing of a song's lyrics goes to a model or a translator."""

import asyncio

import pytest

from app.config import get_settings
from app.services import translation
from app.services.expressions import line_expressions
from app.services.word_alignment import alignment_available


@pytest.fixture
def no_translation(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "lyric_translation", False)
    monkeypatch.setattr(settings, "openai_compatible_key", "a-key")
    monkeypatch.setattr(settings, "deepl_api_key", "a-key")
    return settings


def test_no_feature_uses_the_model(no_translation):
    for feature in ("translation", "cards", "notes", "meanings"):
        assert not no_translation.ai_enabled_for(feature)


def test_the_model_is_used_when_translation_is_allowed(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "lyric_translation", True)
    monkeypatch.setattr(settings, "openai_compatible_key", "a-key")
    monkeypatch.setattr(settings, "ai_features", "all")
    assert settings.ai_enabled_for("translation")


def test_nothing_is_sent_to_a_translator(no_translation, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a translation service was asked")

    monkeypatch.setattr(translation.httpx, "AsyncClient", refuse)
    assert asyncio.run(translation.translate_texts(["la casa", "el mar"], "es")) == [None, None]
    assert asyncio.run(translation.translate_word("casa", "es", context="la casa es grande")) is None
    assert not alignment_available("es")


def test_lines_are_not_searched_for_expressions(no_translation, monkeypatch):
    from app.services import expressions

    async def refuse(*args, **kwargs):
        raise AssertionError("the model was asked")

    monkeypatch.setattr(expressions, "_ask_json", refuse)
    assert asyncio.run(line_expressions("de vez en cuando", "from time to time", "es")) == ()


def test_the_lyrics_say_that_no_translation_is_offered(no_translation):
    from app.routers.lyrics import LyricsResponse

    response = LyricsResponse(
        spotify_track_id="1", track_name="Song", artist_name="Band", lyrics_provider="x", status="found"
    )
    assert response.translation_available is False
