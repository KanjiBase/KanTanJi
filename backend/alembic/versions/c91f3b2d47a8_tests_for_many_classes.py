"""Tests belong to many classes, open at a time, and can be sat directly

Three changes, all on the test side:

* `tests.classroom_id` becomes the `test_classrooms` join table, so one test can
  be set for several classes. A test with no rows there is a *template*.
* `tests.available_from` gates when students may start it.
* `test_submissions` records a test sat from the Tests tab, outside homework.

Existing rows are converted rather than dropped: a test that had a classroom
keeps it as its single entry in the join table.

Revision ID: c91f3b2d47a8
Revises: b4c1d7a95e30
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'c91f3b2d47a8'
down_revision: Union[str, None] = 'b4c1d7a95e30'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'test_classrooms',
        sa.Column('test_id', sa.Uuid(), nullable=False),
        sa.Column('classroom_id', sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ['classroom_id'],
            ['classrooms.id'],
            name=op.f('fk_test_classrooms_classroom_id_classrooms'),
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['test_id'],
            ['tests.id'],
            name=op.f('fk_test_classrooms_test_id_tests'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('test_id', 'classroom_id', name=op.f('pk_test_classrooms')),
    )

    # Carry every existing assignment across before the column goes.
    op.execute(
        'INSERT INTO test_classrooms (test_id, classroom_id) '
        'SELECT id, classroom_id FROM tests WHERE classroom_id IS NOT NULL'
    )
    op.drop_index('ix_tests_classroom_id', table_name='tests')
    op.drop_constraint('fk_tests_classroom_id_classrooms', 'tests', type_='foreignkey')
    op.drop_column('tests', 'classroom_id')

    op.add_column('tests', sa.Column('available_from', sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        'test_submissions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('test_id', sa.Uuid(), nullable=False),
        sa.Column('student_id', sa.Uuid(), nullable=False),
        sa.Column('score', sa.Float(), nullable=False),
        sa.Column('max_score', sa.Float(), nullable=False),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ['student_id'],
            ['users.id'],
            name=op.f('fk_test_submissions_student_id_users'),
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['test_id'],
            ['tests.id'],
            name=op.f('fk_test_submissions_test_id_tests'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_test_submissions')),
    )
    op.create_index(
        op.f('ix_test_submissions_test_id'), 'test_submissions', ['test_id'], unique=False
    )
    op.create_index(
        op.f('ix_test_submissions_student_id'), 'test_submissions', ['student_id'], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_test_submissions_student_id'), table_name='test_submissions')
    op.drop_index(op.f('ix_test_submissions_test_id'), table_name='test_submissions')
    op.drop_table('test_submissions')

    op.drop_column('tests', 'available_from')

    op.add_column('tests', sa.Column('classroom_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(
        'fk_tests_classroom_id_classrooms',
        'tests',
        'classrooms',
        ['classroom_id'],
        ['id'],
        ondelete='SET NULL',
    )
    op.create_index('ix_tests_classroom_id', 'tests', ['classroom_id'], unique=False)
    # One column cannot hold several classes, so a test set for more than one
    # keeps only the first. That loss is why this direction is a last resort.
    op.execute(
        'UPDATE tests SET classroom_id = ('
        '  SELECT classroom_id FROM test_classrooms'
        '  WHERE test_classrooms.test_id = tests.id'
        '  ORDER BY classroom_id LIMIT 1'
        ')'
    )
    op.drop_table('test_classrooms')
