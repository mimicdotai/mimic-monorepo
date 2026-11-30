import pytest

from app.database_url import (
    DEFAULT_DATABASE_URL,
    DatabaseUrlError,
    clean_database_url,
    describe_unusable_value,
    mask_database_url,
    resolve_database_url,
)

RAILWAY = "postgresql://postgres:s3cretPassw0rd@postgres.railway.internal:5432/railway"
EXPECTED = "postgresql+asyncpg://postgres:s3cretPassw0rd@postgres.railway.internal:5432/railway"
SECRET = "s3cretPassw0rd"


@pytest.mark.parametrize(
    "raw",
    [
        RAILWAY,
        EXPECTED,
        f"  {RAILWAY}  ",
        f"\n{RAILWAY}\n",
        f"﻿{RAILWAY}",
        f'"{RAILWAY}"',
        f"'{RAILWAY}'",
        f"“{RAILWAY}”",
        f"DATABASE_URL={RAILWAY}",
        f'DATABASE_URL="{RAILWAY}"',
        f"export DATABASE_URL={RAILWAY}",
        RAILWAY.replace("postgresql://", "postgres://"),
        RAILWAY.replace("postgresql://", "POSTGRESQL://"),
        RAILWAY.replace("postgresql://", "postgresql+psycopg2://"),
        f'PGDATA="/var/lib/postgresql/data"\nDATABASE_URL="{RAILWAY}"\nPGPORT="5432"',
    ],
)
def test_recoverable_values_are_repaired(raw: str) -> None:
    assert clean_database_url(raw) == EXPECTED


def test_tls_options_are_translated_for_asyncpg() -> None:
    raw = "postgresql://u:p@db.example.com/app?sslmode=require&channel_binding=require"
    assert clean_database_url(raw) == "postgresql+asyncpg://u:p@db.example.com/app?ssl=require"


def test_url_encoded_password_is_left_alone() -> None:
    raw = "postgresql://u:p%40ss%25word@db.example.com:5432/app"
    assert clean_database_url(raw) == "postgresql+asyncpg://u:p%40ss%25word@db.example.com:5432/app"


@pytest.mark.parametrize(
    ("raw", "expected_fragment"),
    [
        ("", "set but empty"),
        ("   \n", "set but empty"),
        ("${{Postgres.DATABASE_URL}}", "placeholder"),
        ("postgresql://${{PGUSER}}:${{POSTGRES_PASSWORD}}@${{RAILWAY_PRIVATE_DOMAIN}}:5432/${{PGDATABASE}}", "placeholder"),
        ("postgresql://:@:5432/", "no host name"),
        ("nozomi.proxy.rlwy.net:21313", "only a host and port"),
        ("A=1\nB=2", "2 lines long"),
        (SECRET, "is not a postgresql:// address"),
    ],
)
def test_unusable_values_are_described_without_being_repeated(raw: str, expected_fragment: str) -> None:
    assert clean_database_url(raw) is None
    description = describe_unusable_value(raw)
    assert expected_fragment in description
    with pytest.raises(DatabaseUrlError) as caught:
        resolve_database_url(raw, environ={})
    assert expected_fragment in str(caught.value)
    assert SECRET not in str(caught.value)


def test_error_never_contains_the_password() -> None:
    raw = f"host={SECRET} some text that is not an address"
    with pytest.raises(DatabaseUrlError) as caught:
        resolve_database_url(raw, environ={})
    assert SECRET not in str(caught.value)


def test_not_set_falls_back_to_the_local_default() -> None:
    resolved = resolve_database_url(None, environ={})
    assert resolved.url == DEFAULT_DATABASE_URL
    assert not resolved.repaired


def test_clean_value_is_not_reported_as_repaired() -> None:
    assert resolve_database_url(RAILWAY, environ={}).repaired is False
    assert resolve_database_url(f" {RAILWAY}", environ={}).repaired is True


def test_falls_back_to_another_url_variable() -> None:
    resolved = resolve_database_url("", environ={"DATABASE_PRIVATE_URL": RAILWAY})
    assert resolved.url == EXPECTED
    assert resolved.source == "DATABASE_PRIVATE_URL"


def test_falls_back_to_separate_pg_variables() -> None:
    environ = {
        "PGHOST": "postgres.railway.internal",
        "PGPORT": "5432",
        "PGUSER": "postgres",
        "PGPASSWORD": "p@ss/word",
        "PGDATABASE": "railway",
    }
    resolved = resolve_database_url("${{Postgres.DATABASE_URL}}", environ=environ)
    assert resolved.url == "postgresql+asyncpg://postgres:p%40ss%2Fword@postgres.railway.internal:5432/railway"
    assert resolved.repaired


def test_unfilled_placeholders_in_pg_variables_are_ignored() -> None:
    environ = {"PGHOST": "${{RAILWAY_PRIVATE_DOMAIN}}", "PGUSER": "postgres", "PGDATABASE": "railway"}
    with pytest.raises(DatabaseUrlError):
        resolve_database_url("", environ=environ)


def test_mask_hides_the_password() -> None:
    masked = mask_database_url(EXPECTED)
    assert SECRET not in masked
    assert "postgres.railway.internal" in masked
