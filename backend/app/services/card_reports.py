"""Reports from learners that a card is wrong, and the lists the owner reads them in.

A report keeps the card as the learner saw it, so it still says what was wrong after the card
is edited or deleted. Reports of the same word with the same meaning are read as one group:
three learners saying the same thing is one thing to fix.
"""

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CardReport, Flashcard
from app.services import meaning_checks

# What a learner can tick, and how it is worded where the reports are read.
PROBLEMS = {
    "meaning": "the meaning",
    "reading": "the reading",
    "translation": "the line's translation",
    "note": "the note",
    "word": "the word itself",
    "other": "something else",
}
STATUSES = ("open", "done")
MAX_REPORTS_PER_DAY = 40
MAX_LISTED = 500
# How many different card meanings the automatic checks read, and how many they list.
MAX_CHECKED = 20000
MAX_FLAGGED = 300


class TooManyReports(Exception):
    """One account sent more reports in a day than a careful tester would."""


@dataclass
class ReportedCard:
    """The card as the learner saw it."""

    language: str
    word: str
    selection_type: str = "word"
    reading: str | None = None
    meaning: str = ""
    example_lyric: str = ""
    example_translation: str = ""
    notes: str | None = None
    spotify_track_id: str | None = None
    track_name: str | None = None
    artist_name: str | None = None
    flashcard_id: uuid.UUID | None = None


def _text(value: str | None) -> str:
    return " ".join((value or "").split())


def _optional(value: str | None) -> str | None:
    return _text(value) or None


async def save_report(
    session: AsyncSession,
    user_id: uuid.UUID,
    card: ReportedCard,
    *,
    problems: list[str],
    comment: str,
    source: str,
    corrected_meaning: str | None = None,
) -> CardReport:
    """Keep a report. Sent again for the same card while the first is still open, it replaces
    the first: a learner who adds a note has not found a second fault."""
    ticked = ",".join(name for name in PROBLEMS if name in problems)
    word = _text(card.word)
    meaning = _text(card.meaning)

    same_card = (
        CardReport.flashcard_id == card.flashcard_id
        if card.flashcard_id is not None
        else (CardReport.flashcard_id.is_(None))
        & (CardReport.language == card.language)
        & (CardReport.word == word)
        & (CardReport.meaning == meaning)
    )
    report = await session.scalar(
        select(CardReport)
        .where(CardReport.user_id == user_id, CardReport.status == "open", same_card)
        .order_by(CardReport.created_at.desc())
        .limit(1)
    )
    if report is None:
        since = datetime.now(UTC) - timedelta(days=1)
        sent = await session.scalar(
            select(func.count()).select_from(CardReport).where(
                CardReport.user_id == user_id, CardReport.created_at >= since
            )
        )
        if (sent or 0) >= MAX_REPORTS_PER_DAY:
            raise TooManyReports
        report = CardReport(user_id=user_id, flashcard_id=card.flashcard_id, language=card.language, word=word)
        session.add(report)

    report.selection_type = card.selection_type
    report.word = word
    report.reading = _optional(card.reading)
    report.meaning = meaning
    report.example_lyric = (card.example_lyric or "").strip()
    report.example_translation = (card.example_translation or "").strip()
    report.notes = (card.notes or "").strip() or None
    report.spotify_track_id = _optional(card.spotify_track_id)
    report.track_name = _optional(card.track_name)
    report.artist_name = _optional(card.artist_name)
    report.problems = ticked
    report.comment = comment.strip()
    corrected = _text(corrected_meaning)
    # A "correction" that is the meaning as it stood corrects nothing.
    report.corrected_meaning = corrected if corrected and corrected.casefold() != meaning.casefold() else None
    report.source = source
    await session.commit()
    return report


async def unlink_account(session: AsyncSession, user_id: uuid.UUID) -> None:
    """A deleted account's reports stay as what they say about a word, without the account."""
    await session.execute(
        update(CardReport).where(CardReport.user_id == user_id).values(user_id=None, flashcard_id=None)
    )


async def load_reports(session: AsyncSession, status: str) -> list[CardReport]:
    rows = await session.execute(
        select(CardReport)
        .where(CardReport.status == status)
        .order_by(CardReport.created_at.desc())
        .limit(MAX_LISTED)
    )
    return list(rows.scalars().all())


async def count_reports(session: AsyncSession) -> dict[str, int]:
    rows = await session.execute(select(CardReport.status, func.count()).group_by(CardReport.status))
    counts = {status: 0 for status in STATUSES}
    counts.update({status: count for status, count in rows.all() if status in counts})
    return counts


async def set_status(session: AsyncSession, report_ids: list[uuid.UUID], status: str) -> int:
    if status not in STATUSES or not report_ids:
        return 0
    result = await session.execute(
        update(CardReport).where(CardReport.id.in_(report_ids)).values(status=status)
    )
    await session.commit()
    return result.rowcount or 0


def tester_tag(user_id: uuid.UUID | None) -> str:
    """A short name for who sent a report, the same for the same account and nothing more:
    enough to tell three testers from one tester three times."""
    if user_id is None:
        return "a deleted account"
    return "tester " + hashlib.sha256(user_id.bytes).hexdigest()[:4]


@dataclass
class ReportGroup:
    """Every report of one word shown with one meaning."""

    language: str
    word: str
    reading: str | None
    meaning: str
    reports: list[CardReport] = field(default_factory=list)

    @property
    def testers(self) -> int:
        return len({report.user_id for report in self.reports})

    @property
    def problems(self) -> list[tuple[str, int]]:
        """What was ticked, most often first, in the words of ``PROBLEMS``."""
        counts: dict[str, int] = {}
        for report in self.reports:
            for name in report.problems.split(","):
                if name in PROBLEMS:
                    counts[name] = counts.get(name, 0) + 1
        return [(PROBLEMS[name], count) for name, count in sorted(counts.items(), key=lambda item: -item[1])]

    @property
    def checks(self) -> list[str]:
        """What the automatic checks say about the meaning that was reported."""
        return meaning_checks.serious(meaning_checks.meaning_problems(self.meaning)) if self.meaning else []


def group_reports(reports: list[CardReport]) -> list[ReportGroup]:
    """Reports of the same word with the same meaning together; the most reported first."""
    groups: dict[tuple[str, str, str], ReportGroup] = {}
    for report in reports:
        key = (report.language, report.word.casefold(), report.meaning.casefold())
        group = groups.get(key)
        if group is None:
            group = groups[key] = ReportGroup(report.language, report.word, report.reading, report.meaning)
        group.reports.append(report)
    return sorted(groups.values(), key=lambda group: (-group.testers, -len(group.reports)))


def reports_as_text(groups: list[ReportGroup]) -> str:
    """The reports as plain text, to copy and send to whoever fixes them."""
    lines = [f"Card reports: {sum(len(group.reports) for group in groups)} about {len(groups)} cards"]
    for number, group in enumerate(groups, start=1):
        reading = f" ({group.reading})" if group.reading else ""
        lines.append("")
        lines.append(
            f"{number}. [{group.language}] {group.word}{reading} = \"{group.meaning}\""
            f" - {len(group.reports)} report(s), {group.testers} tester(s)"
        )
        wrong = ", ".join(f"{name} x{count}" if count > 1 else name for name, count in group.problems)
        lines.append(f"   wrong: {wrong or 'not said'}")
        if group.checks:
            lines.append(f"   checks: {'; '.join(group.checks)}")
        seen_lines: set[str] = set()
        for report in group.reports:
            if report.comment:
                lines.append(f"   said: \"{report.comment}\"")
            if report.corrected_meaning:
                lines.append(f"   changed it to: \"{report.corrected_meaning}\"")
            shown = report.example_lyric.strip()
            if shown and shown not in seen_lines:
                seen_lines.add(shown)
                lines.append(f"   line: {shown} | {report.example_translation.strip() or '-'}")
            if report.notes:
                lines.append(f"   note on card: {report.notes}")
    return "\n".join(lines)


@dataclass
class FlaggedMeaning:
    language: str
    word: str
    meaning: str
    cards: int
    problems: list[str]


async def flagged_card_meanings(session: AsyncSession) -> list[FlaggedMeaning]:
    """Meanings on saved word cards that the automatic checks would not let pass, the ones on
    the most cards first."""
    cards = func.count()
    rows = await session.execute(
        select(Flashcard.language, Flashcard.front_word, Flashcard.meaning, cards)
        .where(Flashcard.selection_type == "word")
        .group_by(Flashcard.language, Flashcard.front_word, Flashcard.meaning)
        .order_by(cards.desc(), Flashcard.language, Flashcard.front_word)
        .limit(MAX_CHECKED)
    )
    flagged: list[FlaggedMeaning] = []
    for language, word, meaning, count in rows.all():
        problems = meaning_checks.serious(meaning_checks.meaning_problems(meaning))
        if problems:
            flagged.append(FlaggedMeaning(language, word, meaning or "", count, problems))
        if len(flagged) >= MAX_FLAGGED:
            break
    return flagged


def flagged_as_text(flagged: list[FlaggedMeaning]) -> str:
    lines = [f"Card meanings the checks would not let pass: {len(flagged)}"]
    for item in flagged:
        lines.append(f"[{item.language}] {item.word} = \"{item.meaning}\" ({item.cards} card(s)): {'; '.join(item.problems)}")
    return "\n".join(lines)
