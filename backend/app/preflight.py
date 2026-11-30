"""Checks run before migrations and the server start (``python -m app.preflight``).

A missing or mistyped setting otherwise surfaces as a long traceback from deep inside a library.
This turns it into one short message that says which setting is wrong and how, and never prints
a secret value.
"""

import asyncio
import os
import socket
import sys

from cryptography.fernet import Fernet
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.database_url import DatabaseUrlError, mask_database_url, resolve_database_url

DATABASE_ATTEMPTS = 10
DATABASE_RETRY_SECONDS = 3.0
DATABASE_CONNECT_TIMEOUT_SECONDS = 10.0


def _say(message: str = "") -> None:
    print(message, flush=True)


def _settings_problems(error: ValidationError) -> list[str]:
    problems = []
    for item in error.errors(include_url=False, include_input=False):
        name = ".".join(str(part) for part in item["loc"]).upper() or "settings"
        if item["type"] == "missing":
            problems.append(f"{name} is not set.")
        else:
            message = str(item["msg"]).removeprefix("Value error, ")
            # The database message already names its variable.
            problems.append(message if message.startswith(name) else f"{name}: {message}")
    return problems


def _token_key_problem(key: str) -> str | None:
    try:
        Fernet(key.encode())
    except Exception:  # noqa: BLE001 - any failure means the key is unusable
        return (
            f"TOKEN_ENCRYPTION_KEY is not a valid key (it is {len(key)} characters long). "
            "It must be exactly 44 characters ending in '='. Generate one with: "
            'python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
        )
    return None


def _describe_connection_error(error: BaseException, host: str, database: str) -> str:
    chain: list[BaseException] = []
    current: BaseException | None = error
    while current is not None and current not in chain:
        chain.append(current)
        current = current.__cause__ or current.__context__
    names = {type(item).__name__ for item in chain}

    if any(isinstance(item, socket.gaierror) for item in chain):
        return (
            f'the host name "{host}" could not be found. If it ends in ".railway.internal", the backend and '
            "the database must be in the same Railway project and environment"
        )
    if "InvalidPasswordError" in names or "InvalidAuthorizationSpecificationError" in names:
        return f'the database at "{host}" rejected the user name or password'
    if "InvalidCatalogNameError" in names:
        return f'the server at "{host}" has no database named "{database}"'
    if any(isinstance(item, (ConnectionRefusedError, TimeoutError, asyncio.TimeoutError)) for item in chain):
        return f'"{host}" was found but did not accept the connection (wrong port, or the database is not running)'
    return f'connecting to "{host}" failed with {type(chain[-1]).__name__}'


async def _database_problem(url: str) -> str | None:
    parsed = make_url(url)
    host = parsed.host or "(no host)"
    database = parsed.database or "(no database)"
    last_error: BaseException | None = None

    for attempt in range(1, DATABASE_ATTEMPTS + 1):
        engine = create_async_engine(
            url,
            poolclass=NullPool,
            connect_args={"timeout": DATABASE_CONNECT_TIMEOUT_SECONDS},
        )
        try:
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
            return None
        except Exception as error:  # noqa: BLE001 - every failure is reported below
            last_error = error
            reason = _describe_connection_error(error, host, database)
            # A wrong password or database name will not fix itself; a network that is still
            # coming up will.
            if "rejected the user name" in reason or "has no database named" in reason:
                break
            if attempt < DATABASE_ATTEMPTS:
                _say(f"Database not reachable yet (attempt {attempt} of {DATABASE_ATTEMPTS}): {reason}. Retrying...")
                await asyncio.sleep(DATABASE_RETRY_SECONDS)
        finally:
            await engine.dispose()

    assert last_error is not None
    return f"Could not connect to the database: {_describe_connection_error(last_error, host, database)}."


def main() -> int:
    problems: list[str] = []
    database_url: str | None = None

    try:
        # Imported here so a bad setting is reported below instead of failing the import.
        from app.config import get_settings

        settings = get_settings()
    except ValidationError as error:
        problems.extend(_settings_problems(error))
    else:
        database_url = settings.database_url
        key_problem = _token_key_problem(settings.token_encryption_key)
        if key_problem:
            problems.append(key_problem)

    if database_url is not None:
        try:
            resolved = resolve_database_url(os.environ.get("DATABASE_URL"))
        except DatabaseUrlError:
            resolved = None  # the settings came from somewhere other than the environment
        source = resolved.source if resolved and resolved.url == database_url else "the settings"
        note = " (the configured value needed repairing)" if resolved and resolved.repaired else ""
        _say(f"Database address: {mask_database_url(database_url)}, taken from {source}{note}.")
        database_problem = asyncio.run(_database_problem(database_url))
        if database_problem:
            problems.append(database_problem)

    if problems:
        _say()
        _say("=" * 60)
        _say("MIMIC BACKEND CANNOT START")
        for number, problem in enumerate(problems, start=1):
            _say(f"{number}. {problem}")
        _say("=" * 60)
        return 1

    _say("Startup checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
