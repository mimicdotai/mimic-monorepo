import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.config import get_settings
from app.db.base import Base
from app.db.models import SpotifyCredential, User  # noqa: F401
from app.db.models.playlist import Playlist, PlaylistTrack  # noqa: F401
from app.db.models.track_lyrics import TrackLyrics  # noqa: F401
from app.db.models.flashcard import Flashcard  # noqa: F401
from app.db.models.flashcard_review import FlashcardReview  # noqa: F401
from app.db.models.track_meaning import TrackMeaning  # noqa: F401
from app.db.models.track_lyric_translation import TrackLyricTranslation  # noqa: F401

config = context.config
settings = get_settings()
# Alembic keeps options in a configparser, where a bare "%" (as in a URL-encoded password)
# is interpolation syntax and has to be doubled.
config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
