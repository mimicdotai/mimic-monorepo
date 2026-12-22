"""Card reports: the app sends them, and the owner reads them on a private page.

The page (/reports) is opened with a key the owner sets on the server as REPORTS_KEY. The key
is typed into a form, never put in an address, and the browser is given a cookie that holds a
fingerprint of the key and not the key itself. Without a key set, the page does not exist.
"""

import hashlib
import hmac
import logging
import secrets
import time
import uuid
from html import escape
from typing import Annotated, Literal
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.config import get_settings
from app.db.models import Flashcard, User
from app.db.session import get_session
from app.services import card_repairs, card_reports
from app.services.card_repairs import RepairedMeaning
from app.services.card_reports import FlaggedMeaning, ReportedCard, ReportGroup

router = APIRouter(tags=["card reports"])
logger = logging.getLogger(__name__)

Problem = Literal["meaning", "reading", "translation", "note", "word", "other"]


class ReportCardRequest(BaseModel):
    """The card as the learner saw it, and what they say is wrong with it."""

    # Left out for a card that is not saved yet.
    flashcard_id: uuid.UUID | None = None
    language: str | None = Field(default=None, max_length=16)
    selection_type: Literal["word", "verse"] = "word"
    front_word: str = Field(min_length=1, max_length=512)
    reading: str | None = Field(default=None, max_length=512)
    meaning: str = Field(default="", max_length=2000)
    example_lyric: str = Field(default="", max_length=2000)
    example_translation: str = Field(default="", max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)
    spotify_track_id: str | None = Field(default=None, max_length=64)
    track_name: str | None = Field(default=None, max_length=512)
    artist_name: str | None = Field(default=None, max_length=512)
    problems: list[Problem] = Field(min_length=1, max_length=len(card_reports.PROBLEMS))
    comment: str = Field(default="", max_length=500)
    # The meaning the learner had typed over the card's own, when they sent this from the
    # card's edit screen.
    corrected_meaning: str | None = Field(default=None, max_length=2000)
    source: Literal["review", "card", "draft", "dictionary"] = "card"


@router.post("/flashcards/report", status_code=status.HTTP_204_NO_CONTENT)
async def report_card(
    body: ReportCardRequest,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    """Tell us a card is wrong. The card itself is not changed."""
    if not body.front_word.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The card has no word")
    flashcard_id = body.flashcard_id
    if flashcard_id is not None:
        own = await session.scalar(
            select(Flashcard.id).where(Flashcard.id == flashcard_id, Flashcard.user_id == user.id)
        )
        if own is None:
            flashcard_id = None  # deleted in the meantime: the report is still worth having
    language = (body.language or user.preferred_language or "und").strip().lower()[:16]
    try:
        await card_reports.save_report(
            session,
            user.id,
            ReportedCard(
                language=language,
                word=body.front_word,
                selection_type=body.selection_type,
                reading=body.reading,
                meaning=body.meaning,
                example_lyric=body.example_lyric,
                example_translation=body.example_translation,
                notes=body.notes,
                spotify_track_id=body.spotify_track_id,
                track_name=body.track_name,
                artist_name=body.artist_name,
                flashcard_id=flashcard_id,
            ),
            problems=list(body.problems),
            comment=body.comment,
            source=body.source,
            corrected_meaning=body.corrected_meaning,
        )
    except card_reports.TooManyReports:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="That is a lot of reports for one day. Thank you - try again tomorrow.",
        )
    logger.info("Card report from user %s (%s)", user.id, language)


# --- The owner's page ---------------------------------------------------------------------

pages = APIRouter(include_in_schema=False)

COOKIE = "mimic_reports"
COOKIE_SECONDS = 30 * 24 * 3600
# A shorter key could be guessed by trying.
MIN_KEY_LENGTH = 16
# Wrong keys from one address before it has to wait, and from everyone together.
MAX_WRONG_KEYS = 8
MAX_WRONG_KEYS_OVERALL = 60
WRONG_KEY_WINDOW_SECONDS = 600
MAX_FORM_BYTES = 64_000
TABS = {"open": "Open", "done": "Handled", "checks": "Checks", "repairs": "Repairs"}

_wrong_keys: dict[str, list[float]] = {}


def _key() -> str | None:
    return (get_settings().reports_key or "").strip() or None


def _fingerprint(key: str, purpose: str) -> str:
    return hmac.new(key.encode(), f"mimic-reports-{purpose}-v1".encode(), hashlib.sha256).hexdigest()


def _signed_in(request: Request, key: str) -> bool:
    return hmac.compare_digest(request.cookies.get(COOKIE, ""), _fingerprint(key, "session"))


def _client(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


def _recent(moments: list[float], now: float) -> list[float]:
    return [moment for moment in moments if now - moment < WRONG_KEY_WINDOW_SECONDS]


def _must_wait(client: str) -> bool:
    now = time.monotonic()
    for name in list(_wrong_keys):
        _wrong_keys[name] = _recent(_wrong_keys[name], now)
        if not _wrong_keys[name]:
            del _wrong_keys[name]
    overall = sum(len(moments) for moments in _wrong_keys.values())
    return len(_wrong_keys.get(client, [])) >= MAX_WRONG_KEYS or overall >= MAX_WRONG_KEYS_OVERALL


def _is_local(request: Request) -> bool:
    return (request.url.hostname or "") in ("localhost", "127.0.0.1", "testserver")


async def _form(request: Request) -> dict[str, str]:
    body = await request.body()
    if len(body) > MAX_FORM_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
    fields = parse_qs(body.decode("utf-8", errors="replace"), keep_blank_values=True)
    return {name: values[0] for name, values in fields.items()}


_STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#000;color:#fff;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
font-size:16px;line-height:1.5}
main{max-width:720px;margin:0 auto;padding:24px 16px 64px}
.top{display:flex;align-items:center;justify-content:space-between;gap:12px}
.brand{font-weight:800;font-size:18px;border:1px solid #fff;display:inline-block;padding:4px 10px}
h1{font-size:26px;line-height:1.2;margin:20px 0 4px}
p{margin:0 0 10px}
a{color:#1db954}
.muted{color:#888;font-size:14px}
.tabs{display:flex;gap:8px;margin:16px 0;flex-wrap:wrap}
.tabs a{border:1px solid #333;color:#fff;padding:8px 12px;text-decoration:none;font-weight:700;font-size:14px}
.tabs a.on{border-color:#fff;background:#fff;color:#000}
.card{border:1px solid #333;padding:14px 16px;margin:0 0 14px}
.head{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px;margin-bottom:8px}
.lang{font-size:11px;font-weight:800;letter-spacing:.5px;border:1px solid #888;color:#888;padding:1px 6px}
.word{font-size:22px;font-weight:800;overflow-wrap:anywhere}
.count{margin-left:auto;color:#888;font-size:13px}
.label{display:block;color:#888;font-size:11px;font-weight:800;letter-spacing:.5px;text-transform:uppercase}
.meaning{font-size:18px;overflow-wrap:anywhere}
.check{color:#f5c542;font-size:14px}
ul{list-style:none;margin:10px 0 0;padding:0}
li{border-top:1px solid #222;padding:10px 0}
q{font-weight:700}
.line{margin-top:6px;overflow-wrap:anywhere}
button,input[type=password]{font:inherit}
button{background:#000;color:#fff;border:1px solid #fff;padding:10px 14px;font-weight:700;cursor:pointer}
button.quiet{border-color:#333;color:#888;padding:6px 10px;font-size:13px}
button.main{background:#fff;color:#000}
input[type=password]{width:100%;background:#000;color:#fff;border:1px solid #fff;padding:12px;margin:8px 0 12px}
textarea{width:100%;height:220px;background:#000;color:#fff;border:1px solid #333;margin-top:10px;font:13px/1.4 ui-monospace,monospace}
.note{border:1px solid #f5c542;color:#f5c542;padding:10px 12px;margin:12px 0}
.row{border-top:1px solid #222;padding:10px 0;overflow-wrap:anywhere}
.row .head{margin-bottom:2px}
.word.small{font-size:17px}
.lang,.count{white-space:nowrap}
.was{color:#888;text-decoration:line-through}
"""


def _html(title: str, body: str, *, nonce: str = "", status_code: int = 200) -> HTMLResponse:
    page = (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<meta name="robots" content="noindex, nofollow">\n'
        f"<title>{escape(title)}</title>\n<style>{_STYLE}</style>\n</head>\n<body>\n<main>\n{body}\n</main>\n</body>\n</html>\n"
    )
    script = f"'nonce-{nonce}'" if nonce else "'none'"
    return HTMLResponse(
        page,
        status_code=status_code,
        headers={
            "Cache-Control": "no-store",
            "X-Robots-Tag": "noindex, nofollow",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
            "Content-Security-Policy": (
                f"default-src 'none'; style-src 'unsafe-inline'; script-src {script}; "
                "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
            ),
        },
    )


def render_sign_in(message: str = "", *, with_form: bool = True) -> str:
    note = f'<p class="note">{escape(message)}</p>\n' if message else ""
    form = (
        '<form method="post" action="/reports/sign-in">\n'
        '<label class="label" for="key">Key</label>\n'
        '<input id="key" name="key" type="password" autocomplete="current-password" required>\n'
        '<button class="main" type="submit">Open</button>\n</form>'
    )
    return (
        '<span class="brand">Mimic</span>\n<h1>Card reports</h1>\n'
        '<p class="muted">What learners said is wrong with a card. Private: opened with the key set on the server.</p>\n'
        f"{note}{form if with_form else ''}"
    )


def _day(moment) -> str:
    return f"{moment.day} {moment.strftime('%b %Y')}" if moment else ""


_SOURCES = {
    "review": "during a review",
    "card": "on a saved card",
    "draft": "while making the card",
    "dictionary": "on the word's dictionary page",
}


def _report_item(report) -> str:
    parts = []
    if report.comment:
        parts.append(f"<q>{escape(report.comment)}</q>")
    if report.corrected_meaning:
        parts.append(f'<div>Changed it to: <strong>{escape(report.corrected_meaning)}</strong></div>')
    seen = " · ".join(
        piece
        for piece in (
            card_reports.tester_tag(report.user_id),
            _day(report.created_at),
            _SOURCES.get(report.source, ""),
        )
        if piece
    )
    parts.append(f'<div class="muted">{escape(seen)}</div>')
    if report.example_lyric.strip():
        translation = (
            f'<br><span class="muted">{escape(report.example_translation.strip())}</span>'
            if report.example_translation.strip()
            else ""
        )
        parts.append(f'<div class="line">{escape(report.example_lyric.strip())}{translation}</div>')
    if report.notes:
        parts.append(f'<div class="muted">Note on the card: {escape(report.notes)}</div>')
    song = ", ".join(piece for piece in (report.track_name, report.artist_name) if piece)
    if song:
        parts.append(f'<div class="muted">Song: {escape(song)}</div>')
    return "<li>" + "".join(parts) + "</li>"


def _group_card(group: ReportGroup, *, tab: str, token: str) -> str:
    reading = f'<span class="muted">({escape(group.reading)})</span>' if group.reading else ""
    reports = len(group.reports)
    count = f"{reports} report{'' if reports == 1 else 's'}"
    if group.testers > 1:
        count += f" · {group.testers} testers"
    wrong = ", ".join(f"{escape(name)} ×{times}" if times > 1 else escape(name) for name, times in group.problems)
    checks = (
        f'<p class="check">Automatic checks: {escape("; ".join(group.checks))}</p>' if group.checks else ""
    )
    ids = ",".join(str(report.id) for report in group.reports)
    to, button = ("open", "Open again") if tab == "done" else ("done", "Mark as handled")
    return (
        '<article class="card">\n'
        f'<div class="head"><span class="lang">{escape(group.language.upper())}</span>'
        f'<span class="word">{escape(group.word)}</span>{reading}<span class="count">{count}</span></div>\n'
        f'<p class="meaning"><span class="label">The card says</span>{escape(group.meaning) or "<em>nothing</em>"}</p>\n'
        f'<p><span class="label">Wrong</span>{wrong or "not said"}</p>\n{checks}'
        f"<ul>{''.join(_report_item(report) for report in group.reports)}</ul>\n"
        '<form method="post" action="/reports/status">'
        f'<input type="hidden" name="token" value="{token}"><input type="hidden" name="ids" value="{ids}">'
        f'<input type="hidden" name="status" value="{to}"><input type="hidden" name="show" value="{tab}">'
        f'<button class="quiet" type="submit">{button}</button></form>\n'
        "</article>"
    )


def _tabs(tab: str, counts: dict[str, int], flagged: int | None) -> str:
    numbers = {
        "open": counts.get("open", 0),
        "done": counts.get("done", 0),
        "checks": flagged,
        "repairs": counts.get("repairs"),
    }
    links = []
    for name, title in TABS.items():
        number = "" if numbers[name] is None else f" ({numbers[name]})"
        links.append(f'<a class="{"on" if name == tab else ""}" href="/reports?show={name}">{title}{number}</a>')
    return f'<nav class="tabs">{"".join(links)}</nav>'


def _copy_block(text: str, nonce: str) -> str:
    return (
        '<p><button id="copy" class="main" type="button">Copy all as text</button></p>\n'
        f'<textarea id="copy-text" readonly hidden>{escape(text)}</textarea>\n'
        f'<script nonce="{nonce}">\n'
        "document.getElementById('copy').addEventListener('click', async function () {\n"
        "  var box = document.getElementById('copy-text');\n"
        "  try { await navigator.clipboard.writeText(box.value); this.textContent = 'Copied'; }\n"
        "  catch (error) { box.hidden = false; box.focus(); box.select(); this.textContent = 'Select all and copy'; }\n"
        "});\n</script>"
    )


def _top(token: str) -> str:
    return (
        '<div class="top"><span class="brand">Mimic</span>'
        '<form method="post" action="/reports/sign-out">'
        f'<input type="hidden" name="token" value="{token}">'
        '<button class="quiet" type="submit">Close</button></form></div>\n<h1>Card reports</h1>'
    )


def render_reports(
    groups: list[ReportGroup], *, tab: str, counts: dict[str, int], token: str, nonce: str
) -> str:
    if groups:
        listed = "\n".join(_group_card(group, tab=tab, token=token) for group in groups)
        body = _copy_block(card_reports.reports_as_text(groups), nonce) + "\n" + listed
    elif tab == "done":
        body = '<p class="muted">Nothing has been marked as handled yet.</p>'
    else:
        body = (
            '<p class="muted">No open reports. When a learner taps "This is wrong" on a card, '
            "what they said shows up here.</p>"
        )
    return f"{_top(token)}\n{_tabs(tab, counts, None)}\n{body}"


def render_checks(flagged: list[FlaggedMeaning], *, counts: dict[str, int], token: str, nonce: str) -> str:
    intro = (
        '<p class="muted">Meanings on saved word cards that the automatic checks would not let pass, '
        "whether or not anyone reported them. The ones on the most cards come first.</p>"
    )
    if flagged:
        rows = "".join(
            '<div class="row"><div class="head">'
            f'<span class="lang">{escape(item.language.upper())}</span>'
            f'<strong class="word small">{escape(item.word)}</strong>'
            f'<span class="count">{item.cards}&nbsp;card{"" if item.cards == 1 else "s"}</span></div>'
            f"<div>{escape(item.meaning) or '<em>nothing</em>'}</div>"
            f'<div class="check">{escape("; ".join(item.problems))}</div></div>'
            for item in flagged
        )
        body = _copy_block(card_reports.flagged_as_text(flagged), nonce) + f"\n{rows}"
    else:
        body = '<p class="muted">No saved card has a meaning the checks object to.</p>'
    return f"{_top(token)}\n{_tabs('checks', counts, len(flagged))}\n{intro}\n{body}"


def render_repairs(
    repaired: list[RepairedMeaning], *, examined: int, counts: dict[str, int], token: str, nonce: str
) -> str:
    changed = counts.get("repairs", 0)
    intro = (
        '<p class="muted">Older saved cards that still showed what the dictionary used to say for their word, '
        "and were given the meaning the look-up gives now. A meaning a learner typed is never changed. "
        "Each card is looked at once, in the background, after the server starts.</p>\n"
        f"<p>Looked at so far: <strong>{examined}</strong> card{'' if examined == 1 else 's'}. "
        f"Changed: <strong>{changed}</strong>.</p>"
    )
    if repaired:
        rows = "".join(
            '<div class="row"><div class="head">'
            f'<span class="lang">{escape(item.language.upper())}</span>'
            f'<strong class="word small">{escape(item.word)}</strong>'
            f'<span class="count">{item.cards}&nbsp;card{"" if item.cards == 1 else "s"}</span></div>'
            f'<div class="was">{escape(item.old_meaning) or "nothing"}</div>'
            f"<div>{escape(item.new_meaning)}</div></div>"
            for item in repaired
        )
        body = _copy_block(card_repairs.repaired_as_text(repaired), nonce) + f"\n{rows}"
    else:
        body = '<p class="muted">No card has been changed.</p>'
    return f"{_top(token)}\n{_tabs('repairs', counts, None)}\n{intro}\n{body}"


def _usable_key() -> str:
    """The key, or the answer for a page that cannot be opened."""
    key = _key()
    if key is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return key


def _too_short() -> HTMLResponse:
    message = (
        "The key set on the server (REPORTS_KEY) is too short to be safe. "
        f"Use at least {MIN_KEY_LENGTH} characters."
    )
    return _html(
        "Card reports", render_sign_in(message, with_form=False), status_code=status.HTTP_503_SERVICE_UNAVAILABLE
    )


@pages.get("/reports")
async def reports_page(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    show: str = "open",
) -> Response:
    key = _usable_key()
    if len(key) < MIN_KEY_LENGTH:
        return _too_short()
    if not _signed_in(request, key):
        return _html("Card reports", render_sign_in())
    tab = show if show in TABS else "open"
    token = _fingerprint(key, "form")
    nonce = secrets.token_urlsafe(16)
    examined, changed = await card_repairs.repair_counts(session)
    counts = {**await card_reports.count_reports(session), "repairs": changed}
    if tab == "repairs":
        repaired = await card_repairs.repaired_meanings(session)
        return _html(
            "Card reports",
            render_repairs(repaired, examined=examined, counts=counts, token=token, nonce=nonce),
            nonce=nonce,
        )
    if tab == "checks":
        flagged = await card_reports.flagged_card_meanings(session)
        return _html("Card reports", render_checks(flagged, counts=counts, token=token, nonce=nonce), nonce=nonce)
    groups = card_reports.group_reports(await card_reports.load_reports(session, tab))
    return _html(
        "Card reports", render_reports(groups, tab=tab, counts=counts, token=token, nonce=nonce), nonce=nonce
    )


@pages.post("/reports/sign-in")
async def reports_sign_in(request: Request) -> Response:
    key = _usable_key()
    if len(key) < MIN_KEY_LENGTH:
        return _too_short()
    client = _client(request)
    if _must_wait(client):
        return _html(
            "Card reports",
            render_sign_in("Too many wrong keys. Wait ten minutes and try again."),
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    typed = (await _form(request)).get("key", "").strip()
    if not hmac.compare_digest(typed.encode(), key.encode()):
        _wrong_keys.setdefault(client, []).append(time.monotonic())
        logger.warning("Wrong key for the card reports page")
        return _html(
            "Card reports", render_sign_in("That key is not right."), status_code=status.HTTP_401_UNAUTHORIZED
        )
    response = RedirectResponse("/reports", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        COOKIE,
        _fingerprint(key, "session"),
        max_age=COOKIE_SECONDS,
        path="/reports",
        httponly=True,
        secure=not _is_local(request),
        samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"
    return response


def _own_form(request: Request, key: str, form: dict[str, str]) -> None:
    """Only a form this page made, sent by a signed-in browser, changes anything."""
    if not _signed_in(request, key) or not hmac.compare_digest(form.get("token", ""), _fingerprint(key, "form")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN)


@pages.post("/reports/sign-out")
async def reports_sign_out(request: Request) -> Response:
    key = _usable_key()
    _own_form(request, key, await _form(request))
    response = RedirectResponse("/reports", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(COOKIE, path="/reports")
    return response


@pages.post("/reports/status")
async def reports_set_status(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    key = _usable_key()
    form = await _form(request)
    _own_form(request, key, form)
    ids: list[uuid.UUID] = []
    for raw in form.get("ids", "").split(","):
        try:
            ids.append(uuid.UUID(raw.strip()))
        except ValueError:
            continue
    await card_reports.set_status(session, ids, form.get("status", ""))
    show = form.get("show", "open")
    return RedirectResponse(
        f"/reports?show={show if show in TABS else 'open'}", status_code=status.HTTP_303_SEE_OTHER
    )
