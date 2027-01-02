"""The learner's own switch for AI and machine translation."""

import asyncio
import contextvars
import uuid
from types import SimpleNamespace

from app.auth import deps
from app.config import get_settings, use_machine_help
from app.services.flashcard_settings import load_settings


def _in_a_request(work):
    """Each request has its own setting, as each is answered in its own context."""
    return contextvars.copy_context().run(work)


def test_it_is_on_unless_the_learner_turns_it_off():
    assert load_settings({}).machine_help is True
    assert load_settings({"machine_help": False}).machine_help is False


def test_turned_off_nothing_may_be_translated_or_sent_to_a_model(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "lyric_translation", True)
    monkeypatch.setattr(settings, "openai_compatible_key", "a-key")
    monkeypatch.setattr(settings, "ai_features", "all")

    def off():
        use_machine_help(False)
        return settings.lyrics_may_be_translated, settings.ai_enabled_for("cards")

    def on():
        use_machine_help(True)
        return settings.lyrics_may_be_translated, settings.ai_enabled_for("cards")

    assert _in_a_request(off) == (False, False)
    assert _in_a_request(on) == (True, True)
    # One learner's choice does not carry over to the next request.
    assert _in_a_request(lambda: settings.lyrics_may_be_translated) is True


def test_the_learner_cannot_turn_on_what_the_server_has_off(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "lyric_translation", False)

    def on():
        use_machine_help(True)
        return settings.lyrics_may_be_translated

    assert _in_a_request(on) is False


def test_signing_a_request_in_applies_the_learners_choice(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "lyric_translation", True)

    def signed_in(stored):
        user = SimpleNamespace(id=uuid.uuid4(), flashcard_settings=stored)

        async def find(_session, _user_id):
            return user

        monkeypatch.setattr(deps, "get_user_by_id", find)

        async def request():
            await deps.get_current_user(user.id, SimpleNamespace())
            return settings.lyrics_may_be_translated

        return _in_a_request(lambda: asyncio.run(request()))

    assert signed_in({"machine_help": False}) is False
    assert signed_in({"machine_help": True}) is True
    assert signed_in(None) is True
