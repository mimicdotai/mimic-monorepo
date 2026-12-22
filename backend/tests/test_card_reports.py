"""Reports that a card is wrong: what the app may send, and who may read them."""

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.deps import get_current_user
from app.config import get_settings
from app.db.session import get_session
from app.routers import card_reports as routes
from app.services import card_repairs, card_reports

KEY = "a-long-key-only-the-owner-knows"


def _report(**changes):
    report = {
        "id": uuid.uuid4(),
        "user_id": uuid.uuid4(),
        "flashcard_id": None,
        "language": "ja",
        "selection_type": "word",
        "word": "そば",
        "reading": "そば",
        "meaning": "buckwheat",
        "example_lyric": "A line that was sung",
        "example_translation": "What the line says",
        "notes": None,
        "spotify_track_id": "track",
        "track_name": "A song",
        "artist_name": "A band",
        "problems": "meaning",
        "comment": "",
        "corrected_meaning": None,
        "source": "review",
        "status": "open",
        "created_at": datetime(2026, 12, 21, tzinfo=UTC),
    }
    report.update(changes)
    return SimpleNamespace(**report)


def test_reports_of_one_word_with_one_meaning_are_read_together():
    first, second = uuid.uuid4(), uuid.uuid4()
    groups = card_reports.group_reports(
        [
            _report(user_id=first, comment="it means beside here"),
            _report(user_id=first, problems="meaning,note"),
            _report(user_id=second),
            _report(word="する", meaning="still"),
        ]
    )
    assert [(group.word, len(group.reports), group.testers) for group in groups] == [("そば", 3, 2), ("する", 1, 1)]
    assert groups[0].problems == [("the meaning", 3), ("the note", 1)]


def test_the_text_to_copy_says_what_is_wrong_once_per_line():
    text = card_reports.reports_as_text(
        card_reports.group_reports(
            [
                _report(comment="it means beside here", corrected_meaning="beside"),
                _report(),
                _report(meaning="plural of chat", word="chats", language="fr"),
            ]
        )
    )
    assert 'changed it to: "beside"' in text
    assert '1. [ja] そば (そば) = "buckwheat" - 2 report(s)' in text
    assert 'said: "it means beside here"' in text
    assert text.count("line: A line that was sung | What the line says") == 2  # once for each card
    assert "checks: only points at another form" in text


def test_a_tester_is_told_apart_without_being_named():
    someone = uuid.uuid4()
    assert card_reports.tester_tag(someone) == card_reports.tester_tag(someone)
    assert card_reports.tester_tag(someone) != card_reports.tester_tag(uuid.uuid4())
    assert str(someone)[:8] not in card_reports.tester_tag(someone)
    assert card_reports.tester_tag(None) == "a deleted account"


@pytest.fixture
def site(monkeypatch):
    """The reports page with a key set and three canned reports in place of the database."""
    settings = get_settings()
    monkeypatch.setattr(settings, "reports_key", KEY)
    routes._wrong_keys.clear()
    stored = [_report(comment="<script>alert(1)</script> it means beside"), _report(), _report(status="done", word="する")]
    changed: list[tuple[list[uuid.UUID], str]] = []

    async def load(session, status):
        return [report for report in stored if report.status == status]

    async def count(session):
        return {"open": 2, "done": 1}

    async def flagged(session):
        return [card_reports.FlaggedMeaning("fr", "chats", "plural of chat", 4, ["only points at another form"])]

    async def set_status(session, ids, status):
        changed.append((ids, status))
        return len(ids)

    async def repair_counts(session):
        return 40, 3

    async def repaired(session):
        return [
            card_repairs.RepairedMeaning("es", "son", "tone (pleasant sound)", "to be", 2),
            card_repairs.RepairedMeaning("fr", "<b>de</b>", "The name of the letter D.", "of", 1),
        ]

    monkeypatch.setattr(card_repairs, "repair_counts", repair_counts)
    monkeypatch.setattr(card_repairs, "repaired_meanings", repaired)
    monkeypatch.setattr(card_reports, "load_reports", load)
    monkeypatch.setattr(card_reports, "count_reports", count)
    monkeypatch.setattr(card_reports, "flagged_card_meanings", flagged)
    monkeypatch.setattr(card_reports, "set_status", set_status)

    app = FastAPI()
    app.include_router(routes.router)
    app.include_router(routes.pages)

    async def no_database():
        yield None

    app.dependency_overrides[get_session] = no_database
    client = TestClient(app, follow_redirects=False)
    return SimpleNamespace(app=app, client=client, stored=stored, changed=changed, settings=settings)


def _sign_in(site) -> None:
    answer = site.client.post("/reports/sign-in", data={"key": KEY})
    assert answer.status_code == 303 and answer.headers["location"] == "/reports"
    cookie = answer.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie and "Path=/reports" in cookie
    assert KEY not in cookie  # the browser keeps a fingerprint, not the key
    site.client.cookies.set(routes.COOKIE, answer.cookies[routes.COOKIE])


def test_without_a_key_the_page_does_not_exist(site, monkeypatch):
    monkeypatch.setattr(site.settings, "reports_key", None)
    assert site.client.get("/reports").status_code == 404
    assert site.client.post("/reports/sign-in", data={"key": ""}).status_code == 404
    assert site.client.post("/reports/status", data={"ids": "", "status": "done"}).status_code == 404


def test_a_short_key_opens_nothing(site, monkeypatch):
    monkeypatch.setattr(site.settings, "reports_key", "short")
    answer = site.client.get("/reports")
    assert answer.status_code == 503 and "too short" in answer.text and "<form" not in answer.text
    assert site.client.post("/reports/sign-in", data={"key": "short"}).status_code == 503


def test_the_reports_are_only_shown_after_the_key(site):
    locked = site.client.get("/reports")
    assert locked.status_code == 200 and 'name="key"' in locked.text
    assert "buckwheat" not in locked.text
    assert locked.headers["cache-control"] == "no-store" and "noindex" in locked.headers["x-robots-tag"]

    wrong = site.client.post("/reports/sign-in", data={"key": "not-the-key-at-all"})
    assert wrong.status_code == 401 and "set-cookie" not in wrong.headers

    _sign_in(site)
    page = site.client.get("/reports")
    assert page.status_code == 200
    assert "buckwheat" in page.text and "2 reports" in page.text and "Open (2)" in page.text
    # What a learner typed is shown as text, never run.
    assert "<script>alert(1)</script>" not in page.text and "&lt;script&gt;alert(1)&lt;/script&gt;" in page.text
    assert "script-src 'nonce-" in page.headers["content-security-policy"]


def test_a_made_up_cookie_opens_nothing(site):
    site.client.cookies.set(routes.COOKIE, "0" * 64)
    assert "buckwheat" not in site.client.get("/reports").text
    assert site.client.post("/reports/status", data={"ids": str(uuid.uuid4()), "status": "done"}).status_code == 403


def test_too_many_wrong_keys_have_to_wait(site):
    for _ in range(routes.MAX_WRONG_KEYS):
        assert site.client.post("/reports/sign-in", data={"key": "wrong"}).status_code == 401
    assert site.client.post("/reports/sign-in", data={"key": KEY}).status_code == 429


def test_marking_as_handled_needs_the_page_s_own_form(site):
    _sign_in(site)
    ids = ",".join(str(report.id) for report in site.stored[:2])
    assert site.client.post("/reports/status", data={"ids": ids, "status": "done"}).status_code == 403
    assert site.changed == []

    token = routes._fingerprint(KEY, "form")
    assert f'name="token" value="{token}"' in site.client.get("/reports").text
    done = site.client.post("/reports/status", data={"ids": ids + ",not-an-id", "status": "done", "token": token, "show": "open"})
    assert done.status_code == 303 and done.headers["location"] == "/reports?show=open"
    assert site.changed == [([report.id for report in site.stored[:2]], "done")]


def test_the_checks_tab_lists_card_meanings_nobody_reported(site):
    _sign_in(site)
    page = site.client.get("/reports?show=checks")
    assert "plural of chat" in page.text and "only points at another form" in page.text and "4&nbsp;cards" in page.text


def test_the_repairs_tab_lists_what_the_repair_changed(site):
    assert "tone (pleasant sound)" not in site.client.get("/reports?show=repairs").text  # not without the key
    _sign_in(site)
    assert "Repairs (3)" in site.client.get("/reports").text
    page = site.client.get("/reports?show=repairs")
    assert page.status_code == 200
    assert "Looked at so far: <strong>40</strong> cards" in page.text and "Changed: <strong>3</strong>" in page.text
    assert "tone (pleasant sound)" in page.text and "to be" in page.text and "2&nbsp;cards" in page.text
    assert "1&nbsp;card<" in page.text
    # A word is shown as text, in the list and in the text to copy.
    assert "<b>de</b>" not in page.text and "&lt;b&gt;de&lt;/b&gt;" in page.text


def test_the_app_sends_a_report_for_a_card_that_is_not_saved_yet(site, monkeypatch):
    user = SimpleNamespace(id=uuid.uuid4(), preferred_language="ja")
    site.app.dependency_overrides[get_current_user] = lambda: user
    saved = []

    async def save(session, user_id, card, *, problems, comment, source, corrected_meaning):
        saved.append((user_id, card, problems, comment, source))
        assert corrected_meaning == "beside"

    monkeypatch.setattr(card_reports, "save_report", save)
    body = {
        "front_word": "そば",
        "meaning": "buckwheat",
        "problems": ["meaning", "note"],
        "comment": "beside",
        "corrected_meaning": "beside",
        "source": "draft",
    }
    assert site.client.post("/flashcards/report", json=body).status_code == 204
    user_id, card, problems, comment, source = saved[0]
    assert (user_id, card.language, card.word, card.flashcard_id) == (user.id, "ja", "そば", None)
    assert (problems, comment, source) == (["meaning", "note"], "beside", "draft")

    assert site.client.post("/flashcards/report", json={**body, "problems": []}).status_code == 422
    assert site.client.post("/flashcards/report", json={**body, "problems": ["everything"]}).status_code == 422
    assert site.client.post("/flashcards/report", json={**body, "comment": "x" * 501}).status_code == 422

    async def too_many(*args, **kwargs):
        raise card_reports.TooManyReports

    monkeypatch.setattr(card_reports, "save_report", too_many)
    assert site.client.post("/flashcards/report", json=body).status_code == 429
