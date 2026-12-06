"""Homework belongs to many classes, and tests get a deadline

* `assignments.classroom_id` becomes the `assignment_classrooms` join table, as
  `tests.classroom_id` did before it, so one piece of homework can be set for
  several classes. Every existing row keeps its class as the single entry.
* `assignments.teacher_id` gains an index: ownership is now checked on it
  rather than through the (single) class.
* `tests.due_at`: after it nobody can start the test.

Revision ID: a6d2f8c41e93
Revises: 9c4e1b7a2d60
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'a6d2f8c41e93'
down_revision: Union[str, None] = '9c4e1b7a2d60'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'assignment_classrooms',
        sa.Column('assignment_id', sa.Uuid(), nullable=False),
        sa.Column('classroom_id', sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ['assignment_id'],
            ['assignments.id'],
            name=op.f('fk_assignment_classrooms_assignment_id_assignments'),
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['classroom_id'],
            ['classrooms.id'],
            name=op.f('fk_assignment_classrooms_classroom_id_classrooms'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint(
            'assignment_id', 'classroom_id', name=op.f('pk_assignment_classrooms')
        ),
    )
    op.create_index(
        op.f('ix_assignment_classrooms_classroom_id'),
        'assignment_classrooms',
        ['classroom_id'],
        unique=False,
    )

    op.execute(
        'INSERT INTO assignment_classrooms (assignment_id, classroom_id) '
        'SELECT id, classroom_id FROM assignments'
    )
    op.drop_index('ix_assignments_classroom_id', table_name='assignments')
    op.drop_constraint(
        'fk_assignments_classroom_id_classrooms', 'assignments', type_='foreignkey'
    )
    op.drop_column('assignments', 'classroom_id')

    op.create_index(
        op.f('ix_assignments_teacher_id'), 'assignments', ['teacher_id'], unique=False
    )
    op.add_column('tests', sa.Column('due_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('tests', 'due_at')
    op.drop_index(op.f('ix_assignments_teacher_id'), table_name='assignments')

    op.add_column('assignments', sa.Column('classroom_id', sa.Uuid(), nullable=True))
    # One column holds one class, so homework set for several keeps the first.
    op.execute(
        'UPDATE assignments SET classroom_id = ('
        '  SELECT classroom_id FROM assignment_classrooms'
        '  WHERE assignment_classrooms.assignment_id = assignments.id'
        '  ORDER BY classroom_id LIMIT 1'
        ')'
    )
    # Homework that lost every class cannot be given one back.
    op.execute('DELETE FROM assignments WHERE classroom_id IS NULL')
    op.alter_column('assignments', 'classroom_id', nullable=False)
    op.create_foreign_key(
        'fk_assignments_classroom_id_classrooms',
        'assignments',
        'classrooms',
        ['classroom_id'],
        ['id'],
        ondelete='CASCADE',
    )
    op.create_index(
        'ix_assignments_classroom_id', 'assignments', ['classroom_id'], unique=False
    )

    op.drop_index(
        op.f('ix_assignment_classrooms_classroom_id'), table_name='assignment_classrooms'
    )
    op.drop_table('assignment_classrooms')
