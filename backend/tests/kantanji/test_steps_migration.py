"""The migration that turns what is in units into steps, and back.

Runs in a database of its own beside ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import json
import uuid

from tests.kantanji.migrating import alembic, needs_database, scratch_database

pytestmark = needs_database

BEFORE, AFTER = "e8c4a1f6d273", "a7d2c5e90b41"


async def test_what_is_in_units_survives_both_ways():
    async with scratch_database(BEFORE) as (name, connection):
        teacher, room, unit, deck = (uuid.uuid4() for _ in range(4))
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
        await connection.execute(
            "INSERT INTO decks (id, slug, title, kind, created_at, updated_at)"
            " VALUES ($1, 'deck', 'Deck', 'library', now(), now())", deck,
        )
        rows = [
            ("lessons", deck, ["1", "2"], "", "", None),
            ("lessons", deck, None, "", "", None),
            ("note", None, None, "Book", "p. 1", "https://example.org"),
            ("note", None, None, "Bare", "", None),
        ]
        for position, (kind, deck_id, keys, title, text, url) in enumerate(rows):
            await connection.execute(
                "INSERT INTO class_unit_items"
                " (id, unit_id, classroom_id, position, kind, deck_id, lesson_keys, title, text, url)"
                " VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)",
                uuid.uuid4(), unit, room, position, kind, deck_id, keys and json.dumps(keys), title, text, url,
            )

        async def contents() -> list[tuple]:
            return [
                (row["kind"], row["deck_id"], row["lesson_keys"] and json.loads(row["lesson_keys"]),
                 row["title"], row["text"], row["url"])
                for row in await connection.fetch("SELECT * FROM class_unit_items ORDER BY position")
            ]

        assert await contents() == rows
        alembic(name, "upgrade", AFTER)
        steps = await connection.fetch("SELECT kind, deck_id, title, settings FROM steps ORDER BY position")
        assert [(row["kind"], row["title"], json.loads(row["settings"])) for row in steps] == [
            ("exercise", "", {"lesson_keys": ["1", "2"]}),
            ("exercise", "", {}),
            ("note", "Book", {"text": "p. 1", "url": "https://example.org"}),
            ("note", "Bare", {}),
        ]

        # Characters have nowhere to go but to the lessons that teach them.
        await connection.execute(
            "INSERT INTO kanji (id, character, onyomi, kunyomi) VALUES (1, '山', '[]', '[]')"
        )
        lesson = await connection.fetchval(
            "INSERT INTO deck_lessons (deck_id, key, name, position) VALUES ($1, '7', 'Seven', 0) RETURNING id", deck
        )
        await connection.execute(
            "INSERT INTO deck_kanji (deck_id, kanji_id, position, lesson_id) VALUES ($1, 1, 0, $2)", deck, lesson
        )
        await connection.execute(
            "INSERT INTO steps (id, unit_id, classroom_id, position, kind, deck_id, title, settings)"
            " VALUES ($1, $2, $3, 9, 'exercise', $4, 'Mountains', $5)",
            uuid.uuid4(), unit, room, deck, json.dumps({"characters": ["山"], "mode": "tango_to_imi"}),
        )
        alembic(name, "downgrade", BEFORE)
        assert await contents() == [*rows, ("lessons", deck, ["7"], "", "", None)]
