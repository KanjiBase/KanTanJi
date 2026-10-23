"""Alembic environment.

Everything lives in the ``kb`` schema, including Alembic's own version table,
so KanjiBase migrations never see (or touch) the mobile backend's tables in
``public`` even though both servers can share one database.
"""

from __future__ import annotations

import asyncio

from alembic import context
from sqlalchemy import pool, text
from sqlalchemy.ext.asyncio import async_engine_from_config

from kanjibase.core.config import DB_SCHEMA, get_settings
from kanjibase.db import models  # noqa: F401 - registers the tables
from kanjibase.db.base import Base

config = context.config
settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.database_url)
target_metadata = Base.metadata


def _configure(connection=None, **kwargs) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        version_table_schema=None if settings.is_sqlite else DB_SCHEMA,
        include_schemas=True,
        include_name=lambda name, type_, _parent: type_ != "schema" or name == DB_SCHEMA,
        compare_type=True,
        **kwargs,
    )


def run_migrations_offline() -> None:
    _configure(url=settings.database_url, literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        # The version table lives in kb, so the schema must exist first.
        context.execute(f"CREATE SCHEMA IF NOT EXISTS {DB_SCHEMA}")
        context.run_migrations()


def _run(connection) -> None:
    if settings.is_sqlite:
        # SQLite (tests) has no schemas.
        connection = connection.execution_options(schema_translate_map={DB_SCHEMA: None})
    else:
        connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {DB_SCHEMA}"))
    _configure(connection)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = async_engine_from_config(config.get_section(config.config_ini_section, {}), prefix="sqlalchemy.", poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(_run)
        await connection.commit()
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
