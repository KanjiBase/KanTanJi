"""Homework and tests are made of parts, which are steps like those of a unit

Revision ID: d7a3f1c94b28
Revises: c5f0a2d86e17
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'd7a3f1c94b28'
down_revision: Union[str, None] = 'c5f0a2d86e17'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

KIND_BEFORE = (
    "num_nonnulls(deck_id, assignment_id, test_id, file_id) ="
    " CASE WHEN kind IN ('exercise', 'homework', 'test', 'file') THEN 1 ELSE 0 END"
    " AND CASE kind WHEN 'exercise' THEN deck_id IS NOT NULL WHEN 'homework' THEN assignment_id IS NOT NULL"
    " WHEN 'test' THEN test_id IS NOT NULL WHEN 'file' THEN file_id IS NOT NULL ELSE true END"
)
KIND_AFTER = (
    "num_nonnulls(deck_id, assignment_id, test_id, file_id) <= 1"
    " AND (deck_id IS NULL OR kind = 'exercise') AND (test_id IS NULL OR kind = 'test')"
    " AND (assignment_id IS NOT NULL) = (kind = 'homework') AND (file_id IS NOT NULL) = (kind = 'file')"
)
CONTAINER = "num_nonnulls(unit_id, homework_id, paper_id) = 1 AND (unit_id IS NULL) = (classroom_id IS NULL)"
assignment_kind = postgresql.ENUM('deck_practice', 'test', name='assignment_kind', create_type=False)


def _refer(column: str, table: str, on_delete: str) -> None:
    name = op.f(f'fk_steps_{column}_{table}')
    op.drop_constraint(name, 'steps', type_='foreignkey')
    op.create_foreign_key(name, 'steps', table, [column], ['id'], ondelete=on_delete)


def upgrade() -> None:
    for column, table in (('homework_id', 'assignments'), ('paper_id', 'tests')):
        op.add_column('steps', sa.Column(column, sa.Uuid(), nullable=True))
        op.create_foreign_key(op.f(f'fk_steps_{column}_{table}'), 'steps', table, [column], ['id'], ondelete='CASCADE')
        op.create_index(op.f(f'ix_steps_{column}'), 'steps', [column])
    op.alter_column('steps', 'unit_id', nullable=True)
    op.alter_column('steps', 'classroom_id', nullable=True)
    op.drop_constraint(op.f('ck_steps_kind'), 'steps', type_='check')
    op.create_check_constraint(op.f('ck_steps_kind'), 'steps', KIND_AFTER)
    op.create_check_constraint(op.f('ck_steps_container'), 'steps', CONTAINER)
    _refer('deck_id', 'decks', 'SET NULL')
    _refer('test_id', 'tests', 'SET NULL')

    # Homework is one exercise or one test: its only part.
    op.execute("""
        INSERT INTO steps (id, homework_id, position, kind, title, settings, deck_id, test_id)
        SELECT gen_random_uuid(), id, 0, CASE kind WHEN 'test' THEN 'test' ELSE 'exercise' END, '',
               CASE kind WHEN 'test' THEN '{}'::jsonb ELSE jsonb_strip_nulls(jsonb_build_object(
                   'mode', coalesce(mode, 'tango_to_imi'), 'question_count', question_count,
                   'lesson_keys', NULLIF(lesson_keys, '[]'), 'max_level', max_level,
                   'labels', NULLIF(labels, '[]'), 'meaning_languages', NULLIF(meaning_languages, '[]')
               )) END,
               CASE kind WHEN 'test' THEN NULL ELSE deck_id END, CASE kind WHEN 'test' THEN test_id END
        FROM assignments
    """)
    op.add_column('assignment_submissions', sa.Column('step_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f('fk_assignment_submissions_step_id_steps'), 'assignment_submissions', 'steps', ['step_id'], ['id'],
        ondelete='SET NULL',
    )
    op.create_index(op.f('ix_assignment_submissions_step_id'), 'assignment_submissions', ['step_id'])
    op.execute(
        "UPDATE assignment_submissions SET step_id = steps.id FROM steps"
        " WHERE steps.homework_id = assignment_submissions.assignment_id"
    )
    op.add_column(
        'assignments', sa.Column('pass_rule', sa.String(length=8), server_default='each', nullable=False)
    )
    op.add_column('assignments', sa.Column('in_order', sa.Boolean(), server_default='false', nullable=False))
    for column in (
        'kind', 'deck_id', 'mode', 'question_count', 'test_id', 'lesson_keys', 'max_level', 'meaning_languages', 'labels',
    ):
        op.drop_column('assignments', column)
    assignment_kind.drop(op.get_bind())

    # A test is its questions: its only part. They keep their ids, which answers name.
    op.execute("""
        INSERT INTO steps (id, paper_id, position, kind, title, settings)
        SELECT gen_random_uuid(), id, 0, 'questions', '', '{}'::jsonb FROM tests
        WHERE EXISTS (SELECT 1 FROM test_questions WHERE test_questions.test_id = tests.id)
    """)
    op.add_column('test_questions', sa.Column('step_id', sa.Uuid(), nullable=True))
    op.execute("UPDATE test_questions SET step_id = steps.id FROM steps WHERE steps.paper_id = test_questions.test_id")
    op.alter_column('test_questions', 'step_id', nullable=False)
    op.create_foreign_key(
        op.f('fk_test_questions_step_id_steps'), 'test_questions', 'steps', ['step_id'], ['id'], ondelete='CASCADE'
    )
    op.create_index(op.f('ix_test_questions_step_id'), 'test_questions', ['step_id'])
    op.drop_column('test_questions', 'test_id')


def downgrade() -> None:
    # The version before knows homework of one exercise or one test: the first
    # there is stays, with what was handed in for it.
    op.execute("""
        CREATE TEMPORARY TABLE kept ON COMMIT DROP AS
        SELECT DISTINCT ON (homework_id) homework_id, id FROM steps
        WHERE homework_id IS NOT NULL AND kind IN ('exercise', 'test') ORDER BY homework_id, position
    """)
    op.execute("DELETE FROM assignments WHERE id NOT IN (SELECT homework_id FROM kept)")
    op.execute("DELETE FROM assignment_submissions WHERE step_id IS NULL OR step_id NOT IN (SELECT id FROM kept)")
    assignment_kind.create(op.get_bind())
    for column, kind in (
        ('kind', assignment_kind), ('deck_id', sa.Uuid()), ('mode', sa.String(length=64)),
        ('question_count', sa.Integer()), ('test_id', sa.Uuid()), ('lesson_keys', postgresql.JSONB()),
        ('max_level', sa.SmallInteger()), ('meaning_languages', postgresql.JSONB()), ('labels', postgresql.JSONB()),
    ):
        op.add_column('assignments', sa.Column(column, kind, nullable=True))
    op.execute("""
        UPDATE assignments SET
            kind = (CASE steps.kind WHEN 'test' THEN 'test' ELSE 'deck_practice' END)::assignment_kind,
            deck_id = steps.deck_id, test_id = steps.test_id, mode = settings->>'mode',
            question_count = (settings->>'question_count')::int, max_level = (settings->>'max_level')::int,
            lesson_keys = settings->'lesson_keys', labels = settings->'labels',
            meaning_languages = settings->'meaning_languages'
        FROM kept JOIN steps ON steps.id = kept.id WHERE kept.homework_id = assignments.id
    """)
    op.alter_column('assignments', 'kind', nullable=False)
    for column, table in (('deck_id', 'decks'), ('test_id', 'tests')):
        op.create_foreign_key(
            op.f(f'fk_assignments_{column}_{table}'), 'assignments', table, [column], ['id'], ondelete='SET NULL'
        )
        op.create_index(op.f(f'ix_assignments_{column}'), 'assignments', [column])
    op.drop_column('assignments', 'pass_rule')
    op.drop_column('assignments', 'in_order')
    op.drop_column('assignment_submissions', 'step_id')

    # A test keeps the questions of all its parts, in one list.
    op.add_column('test_questions', sa.Column('test_id', sa.Uuid(), nullable=True))
    op.execute("""
        UPDATE test_questions SET test_id = placed.paper_id, position = placed.place
        FROM (
            SELECT test_questions.id, steps.paper_id,
                   row_number() OVER (PARTITION BY steps.paper_id ORDER BY steps.position, test_questions.position) - 1 AS place
            FROM test_questions JOIN steps ON steps.id = test_questions.step_id
        ) AS placed WHERE placed.id = test_questions.id
    """)
    op.execute("DELETE FROM test_questions WHERE test_id IS NULL")
    op.alter_column('test_questions', 'test_id', nullable=False)
    op.create_foreign_key(
        op.f('fk_test_questions_test_id_tests'), 'test_questions', 'tests', ['test_id'], ['id'], ondelete='CASCADE'
    )
    op.create_index(op.f('ix_test_questions_test_id'), 'test_questions', ['test_id'])
    op.drop_column('test_questions', 'step_id')

    op.execute(
        "DELETE FROM steps WHERE unit_id IS NULL OR (kind = 'exercise' AND deck_id IS NULL)"
        " OR (kind = 'test' AND test_id IS NULL)"
    )
    op.drop_constraint(op.f('ck_steps_container'), 'steps', type_='check')
    op.drop_constraint(op.f('ck_steps_kind'), 'steps', type_='check')
    op.create_check_constraint(op.f('ck_steps_kind'), 'steps', KIND_BEFORE)
    _refer('deck_id', 'decks', 'CASCADE')
    _refer('test_id', 'tests', 'CASCADE')
    op.alter_column('steps', 'unit_id', nullable=False)
    op.alter_column('steps', 'classroom_id', nullable=False)
    op.drop_column('steps', 'homework_id')
    op.drop_column('steps', 'paper_id')
