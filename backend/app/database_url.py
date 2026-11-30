"""Work out the database connection URL from the environment.

Hosting dashboards make it easy to paste something that is almost a connection string: quotes
around it, a leading space or line break, ``NAME=value``, the ``postgres://`` spelling, or a whole
block of settings with the address somewhere inside. Those are repaired here. When nothing usable
is left, the error says what kind of value arrived without ever repeating it, because the value
may contain the database password.
"""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

DEFAULT_DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/mimic"

# Other names hosting providers use for the same connection string, tried in this order.
ALTERNATIVE_URL_VARIABLES = (
    "DATABASE_PRIVATE_URL",
    "POSTGRES_URL",
    "POSTGRESQL_URL",
    "DATABASE_PUBLIC_URL",
)

_URL_IN_TEXT = re.compile(r"postgres(?:ql)?(?:\+[a-z0-9_]+)?://[^\s'\"`<>]+", re.IGNORECASE)
_HOST_AND_PORT = re.compile(r"[\w.-]+:\d+")
# Byte-order mark and zero-width characters that survive copy and paste but are not whitespace.
_INVISIBLE = "﻿​‌‍⁠"
_QUOTES = "'\"`‘’“”"
_PLACEHOLDER_MARKERS = ("${{", "}}", "${")


class DatabaseUrlError(ValueError):
    """The database address is unusable. The message never contains the address itself."""


@dataclass(frozen=True)
class ResolvedDatabaseUrl:
    url: str
    source: str  # where it came from, for the startup log
    repaired: bool  # True when the value had to be cleaned up or a fallback was used


def _strip_wrapping(value: str) -> str:
    text = value.strip().strip(_INVISIBLE).strip()
    while len(text) >= 2 and text[0] in _QUOTES and text[-1] in _QUOTES:
        text = text[1:-1].strip()
    return text


def _to_asyncpg_url(candidate: str) -> str | None:
    _, _, rest = candidate.partition("://")
    text = f"postgresql+asyncpg://{rest}"
    # asyncpg spells the TLS option "ssl" and does not know channel_binding.
    text = text.replace("sslmode=", "ssl=")
    text = text.replace("&channel_binding=require", "")
    text = text.replace("?channel_binding=require&", "?")
    text = text.replace("?channel_binding=require", "")
    try:
        parsed = make_url(text)
    except (ArgumentError, ValueError):
        return None
    if not parsed.host:
        return None
    return text


def clean_database_url(raw: object) -> str | None:
    """Return a usable ``postgresql+asyncpg://`` URL found in ``raw``, or None."""
    if not isinstance(raw, str):
        return None
    for match in _URL_IN_TEXT.finditer(_strip_wrapping(raw)):
        candidate = match.group(0).rstrip(",;").rstrip(_QUOTES)
        if any(marker in candidate for marker in _PLACEHOLDER_MARKERS):
            continue  # a template the host never filled in
        url = _to_asyncpg_url(candidate)
        if url is not None:
            return url
    return None


def describe_unusable_value(raw: object) -> str:
    """Say what is wrong with a value in words, without repeating any of it."""
    if raw is None:
        return "is not set"
    if not isinstance(raw, str):
        return "is not text"
    text = _strip_wrapping(raw)
    length = len(raw)
    if not text:
        return (
            "is set but empty. On Railway that means the reference in it did not resolve: "
            "the database service's own DATABASE_URL variable is missing or broken, "
            "or the reference names a service that does not exist"
        )
    if any(marker in text for marker in _PLACEHOLDER_MARKERS):
        return (
            f"still contains a ${{{{...}}}} placeholder that was not filled in ({length} characters). "
            "It was probably copied from the database service's raw settings instead of being added as a reference"
        )
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) > 1:
        return (
            f"is {len(lines)} lines long ({length} characters). "
            "It looks like several settings pasted together, not one database address"
        )
    if _URL_IN_TEXT.search(text):
        return f"contains a postgresql:// address with no host name in it ({length} characters)"
    if _HOST_AND_PORT.fullmatch(text):
        return f"is only a host and port ({length} characters), without the user, password and database name"

    def has(fragment: str) -> str:
        return "yes" if fragment in text else "no"

    return (
        f"is {length} characters long and is not a postgresql:// address "
        f"(contains '://': {has('://')}, '@': {has('@')}, '=': {has('=')}, spaces: {has(' ')})"
    )


def _url_from_parts(environ: Mapping[str, str]) -> str | None:
    """Build the URL from the separate PGHOST / PGUSER / ... variables, when they are present."""

    def get(*names: str) -> str | None:
        for name in names:
            value = _strip_wrapping(environ.get(name) or "")
            if value and not any(marker in value for marker in _PLACEHOLDER_MARKERS):
                return value
        return None

    host = get("PGHOST")
    user = get("PGUSER", "POSTGRES_USER")
    database = get("PGDATABASE", "POSTGRES_DB")
    if not host or not user or not database:
        return None
    port_text = get("PGPORT")
    port = int(port_text) if port_text and port_text.isdigit() else None
    url = URL.create(
        "postgresql+asyncpg",
        username=user,
        password=get("PGPASSWORD", "POSTGRES_PASSWORD"),
        host=host,
        port=port,
        database=database,
    )
    return url.render_as_string(hide_password=False)


def resolve_database_url(raw: object, environ: Mapping[str, str] | None = None) -> ResolvedDatabaseUrl:
    """Turn the configured value into a usable URL, falling back to other variables.

    ``raw`` is the DATABASE_URL setting, or None when it is not set at all. Raises
    DatabaseUrlError when DATABASE_URL is set to something unusable and nothing else can stand in.
    """
    if environ is None:
        environ = os.environ

    url = clean_database_url(raw)
    if url is not None:
        untouched = isinstance(raw, str) and url in (raw, raw.replace("postgresql://", "postgresql+asyncpg://", 1))
        return ResolvedDatabaseUrl(url=url, source="DATABASE_URL", repaired=not untouched)

    for name in ALTERNATIVE_URL_VARIABLES:
        url = clean_database_url(environ.get(name))
        if url is not None:
            return ResolvedDatabaseUrl(url=url, source=name, repaired=True)

    url = _url_from_parts(environ)
    if url is not None:
        return ResolvedDatabaseUrl(url=url, source="PGHOST, PGUSER, PGPASSWORD and PGDATABASE", repaired=True)

    if raw is None:
        return ResolvedDatabaseUrl(url=DEFAULT_DATABASE_URL, source="the built-in local default", repaired=False)

    raise DatabaseUrlError(
        f"DATABASE_URL {describe_unusable_value(raw)}. "
        "It must be one address of the form postgresql://user:password@host:port/database. "
        "On Railway: open the backend service > Variables, remove DATABASE_URL, then use "
        "New Variable > Add Reference > DATABASE_URL (Postgres), and press Deploy."
    )


def mask_database_url(url: str) -> str:
    """The URL with the password replaced, safe to print."""
    try:
        return make_url(url).render_as_string(hide_password=True)
    except (ArgumentError, ValueError):
        return "(unreadable address)"
