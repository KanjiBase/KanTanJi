"""The migration that gives every past answer its item and skill.

Runs in a database of its own beside ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

import asyncpg
import pytest

URL = os.environ.get("KANTANJI_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="KANTANJI_DATABASE_URL is not set")

BACKEND = Path(__file__).resolve().parents[2]
BEFORE, AFTER = "f3a9c6d1b728", "b7d1e4f8a350"


def _alembic(database: str, *command: str) -> None:
    done = subprocess.run(
        [sys.executable, "-m", "alembic", *command],
        cwd=BACKEND,
        env={**os.environ, "KANTANJI_DATABASE_URL": f"{URL.rsplit('/', 1)[0]}/{database}"},
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr


@pytest.fixture
async def database():
    name = f"answer_items_{uuid.uuid4().hex[:8]}"
    server = URL.replace("postgresql+asyncpg", "postgresql")
    admin = await asyncpg.connect(server)
    await admin.execute(f'CREATE DATABASE "{name}"')
    try:
        _alembic(name, "upgrade", BEFORE)
        connection = await asyncpg.connect(f"{server.rsplit('/', 1)[0]}/{name}")
        try:
            yield name, connection
        finally:
            await connection.close()
    finally:
        await admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
        await admin.close()


async def test_past_answers_get_their_item_and_skill(database):
    name, connection = database
    user, word = uuid.uuid4(), uuid.uuid4()
    await connection.execute(
        "INSERT INTO users (id, username, display_name, password_hash, role, created_at, updated_at)"
        " VALUES ($1, 'learner', 'Learner', 'x', 'student', now(), now())",
        user,
    )
    expected = {
        "tango_to_imi": ("word:kb-1", "meaning"),
        "tango_to_reading": (f"word:{word}", "reading"),
        "imi_to_tango": ("word:kb-1", "recall"),
        "imi_to_reading": (None, "recall"),
        "test": (None, None),
    }
    named = {"tango_to_imi": ("kb-1", word), "tango_to_reading": (None, word), "imi_to_tango": ("kb-1", None)}
    for mode in expected:
        kb, vocab = named.get(mode, (None, None))
        await connection.execute(
            "INSERT INTO answer_events (user_id, answered_at, source, attempt_id, mode, vocab_id, kb_entity_id, word, credit)"
            " VALUES ($1, now(), 'practice', $2, $3, $4, $5, '水', 1)",
            user, uuid.uuid4(), mode, vocab, kb,
        )

    _alembic(name, "upgrade", AFTER)
    rows = await connection.fetch("SELECT mode, item, skill, self_graded FROM answer_events")
    assert {row["mode"]: (row["item"], row["skill"]) for row in rows} == expected
    assert not any(row["self_graded"] for row in rows)

    _alembic(name, "downgrade", BEFORE)
    assert await connection.fetchval("SELECT count(*) FROM answer_events") == len(expected)
