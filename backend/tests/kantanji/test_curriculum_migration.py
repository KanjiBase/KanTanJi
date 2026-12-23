"""The migration that turns what a class studied into its curriculum, and back.

Runs in a database of its own beside ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import json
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
BEFORE, AFTER = "d6b9e3f8a025", "e8c4a1f6d273"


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
    name = f"curriculum_{uuid.uuid4().hex[:8]}"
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


async def test_what_a_class_studied_survives_both_ways(database):
    name, connection = database
    teacher, decks = uuid.uuid4(), [uuid.uuid4(), uuid.uuid4()]
    czech, plain, empty = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await connection.execute(
        "INSERT INTO users (id, username, display_name, password_hash, role, created_at, updated_at)"
        " VALUES ($1, 'teacher', 'Teacher', 'x', 'teacher', now(), now())",
        teacher,
    )
    for room, language in ((czech, "cs"), (plain, None), (empty, None)):
        await connection.execute(
            "INSERT INTO classrooms (id, teacher_id, name, description, join_code, archived, meaning_language,"
            " created_at, updated_at) VALUES ($1, $2, 'Class', '', $3, false, $4, now(), now())",
            room, teacher, room.hex[:6], language,
        )
    for deck in decks:
        await connection.execute(
            "INSERT INTO decks (id, slug, title, kind, created_at, updated_at)"
            " VALUES ($1, $2, 'Deck', 'library', now(), now())",
            deck, deck.hex,
        )
    studied = [(czech, decks[1], 0, ["2", "1"]), (czech, decks[0], 1, None), (plain, decks[0], 0, ["1"])]
    for room, deck, position, keys in studied:
        await connection.execute(
            "INSERT INTO classroom_studies (classroom_id, deck_id, position, lesson_keys) VALUES ($1, $2, $3, $4)",
            room, deck, position, None if keys is None else json.dumps(keys),
        )

    async def studies() -> list[tuple]:
        rows = await connection.fetch("SELECT * FROM classroom_studies ORDER BY classroom_id, position")
        return [(r["classroom_id"], r["deck_id"], r["lesson_keys"] and json.loads(r["lesson_keys"])) for r in rows]

    before = await studies()
    _alembic(name, "upgrade", AFTER)
    units = await connection.fetch("SELECT id, classroom_id, title, opening, opens_at FROM class_units")
    assert {(u["classroom_id"], u["title"], u["opening"], u["opens_at"]) for u in units} == {
        (czech, "Co studujeme", "now", None), (plain, "What we study", "now", None),
    }

    # One more unit open by now adds its lessons, one still closed does not.
    for days, keys in ((-1, ["2", "1"]), (1, ["3"])):
        extra = uuid.uuid4()
        await connection.execute(
            "INSERT INTO class_units (id, classroom_id, position, title, opening, opens_at)"
            " VALUES ($1, $2, $3, 'More', 'at', now() + make_interval(days => $4))",
            extra, plain, days + 2, days,
        )
        await connection.execute(
            "INSERT INTO class_unit_items (id, unit_id, classroom_id, position, kind, deck_id, lesson_keys, title, text)"
            " VALUES ($1, $2, $3, 0, 'lessons', $4, $5, '', '')",
            uuid.uuid4(), extra, plain, decks[0], json.dumps(keys),
        )
    _alembic(name, "downgrade", BEFORE)
    assert await studies() == [
        (room, deck, ["1", "2"] if room == plain else keys) for room, deck, keys in before
    ]
