"""The migration that makes homework and tests of parts, and back. Runs in a database of its own."""

from __future__ import annotations

import json
import uuid

from tests.kantanji.migrating import alembic, needs_database, scratch_database

pytestmark = needs_database

BEFORE, AFTER = "c5f0a2d86e17", "d7a3f1c94b28"
CHOSEN = {"mode": "imi_to_tango", "question_count": 7, "lesson_keys": ["L1"], "max_level": 1, "labels": ["n5"], "meaning_languages": ["cs"]}


async def test_homework_and_tests_keep_what_they_were_and_what_was_handed_in():
    async with scratch_database(BEFORE) as (name, connection):
        teacher, room, deck, test, empty, practice, plain, exam = (uuid.uuid4() for _ in range(8))
        await connection.execute(
            "INSERT INTO users (id, username, display_name, password_hash, role, created_at, updated_at)"
            " VALUES ($1, 'teacher', 'Teacher', 'x', 'teacher', now(), now())", teacher,
        )
        await connection.execute(
            "INSERT INTO classrooms (id, teacher_id, name, description, join_code, archived, created_at, updated_at)"
            " VALUES ($1, $2, 'Class', '', 'ABCDEF', false, now(), now())", room, teacher,
        )
        await connection.execute(
            "INSERT INTO decks (id, slug, title, kind, owner_id, created_at, updated_at)"
            " VALUES ($1, 'own', 'Own', 'personal', $2, now(), now())", deck, teacher,
        )
        for one, title in ((test, "Test"), (empty, "Empty")):
            await connection.execute(
                "INSERT INTO tests (id, teacher_id, title, description, created_at, updated_at)"
                " VALUES ($1, $2, $3, '', now(), now())", one, teacher, title,
            )
        questions = [uuid.uuid4() for _ in range(2)]
        for position, question in enumerate(questions):
            await connection.execute(
                "INSERT INTO test_questions (id, test_id, position, answer_type, prompt, prompt_note, expected_text, points)"
                " VALUES ($1, $2, $3, 'text', 'x', '', 'y', 1)", question, test, position,
            )

        async def homework(one: uuid.UUID, kind: str, **columns) -> None:
            given = {"id": one, "teacher_id": teacher, "title": kind, "instructions": "", "min_pass_rate": 0.6, **columns}
            places = ", ".join(f"${index + 1}" for index in range(len(given)))
            await connection.execute(
                f"INSERT INTO assignments ({', '.join(given)}, kind, created_at, updated_at)"
                f" VALUES ({places}, '{kind}', now(), now())", *given.values(),
            )
            await connection.execute(
                "INSERT INTO assignment_submissions (id, assignment_id, student_id, score, max_score, pass_rate, passed, late,"
                " submitted_at, completed_offline) VALUES ($1, $2, $3, 1, 1, 1, true, false, now(), false)",
                uuid.uuid4(), one, teacher,
            )

        columns = {key: json.dumps(value) if isinstance(value, list) else value for key, value in CHOSEN.items()}
        await homework(practice, "deck_practice", deck_id=deck, **columns)
        await homework(plain, "deck_practice", deck_id=deck, lesson_keys="[]", labels="null")
        await homework(exam, "test", test_id=test)

        alembic(name, "upgrade", AFTER)
        parts = {row["homework_id"]: row for row in await connection.fetch("SELECT * FROM steps WHERE homework_id IS NOT NULL")}
        assert json.loads(parts[practice]["settings"]) == CHOSEN and parts[practice]["deck_id"] == deck
        assert json.loads(parts[plain]["settings"]) == {"mode": "tango_to_imi"}
        assert (parts[exam]["kind"], parts[exam]["test_id"]) == ("test", test)
        filed = await connection.fetch("SELECT assignment_id, step_id FROM assignment_submissions")
        assert {row["assignment_id"]: row["step_id"] for row in filed} == {one: row["id"] for one, row in parts.items()}
        [paper] = await connection.fetch("SELECT * FROM steps WHERE paper_id IS NOT NULL")
        assert (paper["paper_id"], paper["kind"]) == (test, "questions")
        kept = await connection.fetch("SELECT id FROM test_questions WHERE step_id = $1 ORDER BY position", paper["id"])
        assert [row["id"] for row in kept] == questions

        # What the version before cannot show: a second part, homework of questions alone, a part of a test.
        async def part(position: int, kind: str, **container) -> uuid.UUID:
            [(column, owner)] = container.items()
            made = uuid.uuid4()
            await connection.execute(
                f"INSERT INTO steps (id, {column}, position, kind, title, settings) VALUES ($1, $2, $3, $4, '', '{{}}')",
                made, owner, position, kind,
            )
            return made

        async def question(step: uuid.UUID) -> uuid.UUID:
            made = uuid.uuid4()
            await connection.execute(
                "INSERT INTO test_questions (id, step_id, position, answer_type, prompt, prompt_note, points)"
                " VALUES ($1, $2, 0, 'text', 'x', '', 1)", made, step,
            )
            return made

        await question(await part(1, "questions", homework_id=practice))
        await part(1, "note", paper_id=test)
        more = await question(await part(2, "questions", paper_id=test))
        await connection.execute("DELETE FROM steps WHERE homework_id = $1", plain)
        await question(await part(0, "questions", homework_id=plain))

        alembic(name, "downgrade", BEFORE)
        left = {row["id"]: row for row in await connection.fetch("SELECT * FROM assignments")}
        assert set(left) == {practice, exam}
        back = left[practice]
        assert {key: json.loads(back[key]) if isinstance(value, list) else back[key] for key, value in CHOSEN.items()} == CHOSEN
        assert (back["kind"], back["deck_id"], left[exam]["kind"], left[exam]["test_id"]) == ("deck_practice", deck, "test", test)
        assert await connection.fetchval("SELECT count(*) FROM assignment_submissions") == 2
        rows = await connection.fetch("SELECT id, position FROM test_questions WHERE test_id = $1 ORDER BY position", test)
        assert [(row["id"], row["position"]) for row in rows] == [(questions[0], 0), (questions[1], 1), (more, 2)]
        assert await connection.fetchval("SELECT count(*) FROM test_questions") == 3
        assert await connection.fetchval("SELECT count(*) FROM steps") == 0
