"""The migration that lets units and steps wait, and back. Runs in a database of its own."""

from __future__ import annotations

import uuid

import asyncpg
import pytest

from tests.kantanji.migrating import alembic, needs_database, scratch_database

pytestmark = needs_database

BEFORE, AFTER = "a7d2c5e90b41", "b3e9d1c74f58"


async def test_a_plan_survives_both_ways_and_conditions_go_with_either_end():
    async with scratch_database(BEFORE) as (name, connection):
        teacher, room, first, second, step = (uuid.uuid4() for _ in range(5))
        await connection.execute(
            "INSERT INTO users (id, username, display_name, password_hash, role, created_at, updated_at)"
            " VALUES ($1, 'teacher', 'Teacher', 'x', 'teacher', now(), now())", teacher,
        )
        await connection.execute(
            "INSERT INTO classrooms (id, teacher_id, name, description, join_code, archived, created_at, updated_at)"
            " VALUES ($1, $2, 'Class', '', 'ABCDEF', false, now(), now())", room, teacher,
        )
        for position, unit in enumerate((first, second)):
            await connection.execute(
                "INSERT INTO class_units (id, classroom_id, position, title, opening) VALUES ($1, $2, $3, 'Unit', 'now')",
                unit, room, position,
            )
        await connection.execute(
            "INSERT INTO steps (id, unit_id, classroom_id, position, kind, title, settings)"
            " VALUES ($1, $2, $3, 0, 'note', 'Book', '{}')", step, second, room,
        )

        alembic(name, "upgrade", AFTER)
        assert await connection.fetchval("SELECT opens_at FROM steps") is None
        wait = "INSERT INTO unlock_conditions (id, unit_id, step_id, needs_unit_id, handed_in) VALUES ($1, $2, $3, $4, false)"
        await connection.execute(wait, uuid.uuid4(), None, step, first)
        with pytest.raises(asyncpg.CheckViolationError):
            await connection.execute(wait, uuid.uuid4(), second, step, first)
        await connection.execute("DELETE FROM class_units WHERE id = $1", first)
        assert await connection.fetchval("SELECT count(*) FROM unlock_conditions") == 0

        alembic(name, "downgrade", BEFORE)
        assert await connection.fetchval("SELECT title FROM steps") == "Book"
