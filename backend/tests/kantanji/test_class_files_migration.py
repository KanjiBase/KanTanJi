"""The migration that adds files, readings and marks, and back. Runs in a database of its own."""

from __future__ import annotations

import json
import uuid

import asyncpg
import pytest

from tests.kantanji.migrating import alembic, needs_database, scratch_database

pytestmark = needs_database

BEFORE, AFTER = "b3e9d1c74f58", "c5f0a2d86e17"


async def test_what_the_version_before_cannot_show_goes_and_the_rest_stays():
    async with scratch_database(BEFORE) as (name, connection):
        teacher, room, unit, note, file = (uuid.uuid4() for _ in range(5))
        await connection.execute(
            "INSERT INTO users (id, username, display_name, password_hash, role, created_at, updated_at)"
            " VALUES ($1, 'teacher', 'Teacher', 'x', 'teacher', now(), now())", teacher,
        )
        await connection.execute(
            "INSERT INTO classrooms (id, teacher_id, name, description, join_code, archived, created_at, updated_at)"
            " VALUES ($1, $2, 'Class', '', 'ABCDEF', false, now(), now())", room, teacher,
        )
        await connection.execute(
            "INSERT INTO class_units (id, classroom_id, position, title, opening) VALUES ($1, $2, 0, 'Unit', 'now')",
            unit, room,
        )

        async def step(kind: str, settings: dict, step_id: uuid.UUID | None = None, **more) -> None:
            columns = {"id": step_id or uuid.uuid4(), "unit_id": unit, "classroom_id": room, "position": 0,
                       "kind": kind, "title": kind, "settings": json.dumps(settings), **more}
            places = ", ".join(f"${index + 1}" for index in range(len(columns)))
            await connection.execute(
                f"INSERT INTO steps ({', '.join(columns)}) VALUES ({places})", *columns.values()
            )

        await step("note", {"text": "x"}, note)
        alembic(name, "upgrade", AFTER)
        await connection.execute(
            "INSERT INTO class_files (id, classroom_id, owner_id, digest, name, mime, size, always_available)"
            " VALUES ($1, $2, $3, 'd', 'a.pdf', 'application/pdf', 1, false)", file, room, teacher,
        )
        await step("file", {}, file_id=file)
        await step("reading", {"text": "山", "mark": True})
        with pytest.raises(asyncpg.CheckViolationError):
            await step("file", {})
        await connection.execute("""UPDATE steps SET settings = '{"text": "x", "mark": true}' WHERE id = $1""", note)
        await connection.execute("INSERT INTO step_marks (step_id, user_id, marked_at) VALUES ($1, $2, now())", note, teacher)

        alembic(name, "downgrade", BEFORE)
        [left] = await connection.fetch("SELECT id, settings FROM steps")
        assert (left["id"], json.loads(left["settings"])) == (note, {"text": "x"})
