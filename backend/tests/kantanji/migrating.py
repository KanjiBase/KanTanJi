"""For tests of migrations: a database of their own, at a chosen revision."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import asyncpg
import pytest

URL = os.environ.get("KANTANJI_DATABASE_URL", "")
BACKEND = Path(__file__).resolve().parents[2]

needs_database = pytest.mark.skipif(not URL, reason="KANTANJI_DATABASE_URL is not set")


def alembic(database: str, *command: str) -> None:
    done = subprocess.run(
        [sys.executable, "-m", "alembic", *command],
        cwd=BACKEND,
        env={**os.environ, "KANTANJI_DATABASE_URL": f"{URL.rsplit('/', 1)[0]}/{database}"},
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr


@asynccontextmanager
async def scratch_database(revision: str):
    """Its name and a connection to it; dropped in the end."""
    name = f"migration_{uuid.uuid4().hex[:8]}"
    server = URL.replace("postgresql+asyncpg", "postgresql")
    admin = await asyncpg.connect(server)
    await admin.execute(f'CREATE DATABASE "{name}"')
    try:
        alembic(name, "upgrade", revision)
        connection = await asyncpg.connect(f"{server.rsplit('/', 1)[0]}/{name}")
        try:
            yield name, connection
        finally:
            await connection.close()
    finally:
        await admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
        await admin.close()
