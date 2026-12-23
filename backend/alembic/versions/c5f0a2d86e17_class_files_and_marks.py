"""Files of a class, steps that show them or a passage to read, and steps marked as done

Revision ID: c5f0a2d86e17
Revises: b3e9d1c74f58
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'c5f0a2d86e17'
down_revision: Union[str, None] = 'b3e9d1c74f58'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BEFORE = (
    "CASE kind"
    " WHEN 'exercise' THEN deck_id IS NOT NULL AND assignment_id IS NULL AND test_id IS NULL"
    " WHEN 'homework' THEN assignment_id IS NOT NULL AND deck_id IS NULL AND test_id IS NULL"
    " WHEN 'test' THEN test_id IS NOT NULL AND deck_id IS NULL AND assignment_id IS NULL"
    " ELSE deck_id IS NULL AND assignment_id IS NULL AND test_id IS NULL END"
)
AFTER = (
    "num_nonnulls(deck_id, assignment_id, test_id, file_id) ="
    " CASE WHEN kind IN ('exercise', 'homework', 'test', 'file') THEN 1 ELSE 0 END"
    " AND CASE kind WHEN 'exercise' THEN deck_id IS NOT NULL WHEN 'homework' THEN assignment_id IS NOT NULL"
    " WHEN 'test' THEN test_id IS NOT NULL WHEN 'file' THEN file_id IS NOT NULL ELSE true END"
)


def _check(rule: str) -> None:
    op.drop_constraint(op.f('ck_steps_kind'), 'steps', type_='check')
    op.create_check_constraint(op.f('ck_steps_kind'), 'steps', rule)


def upgrade() -> None:
    op.create_table(
        'class_files',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('classroom_id', sa.Uuid(), nullable=False),
        sa.Column('owner_id', sa.Uuid(), nullable=False),
        sa.Column('digest', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('mime', sa.String(length=128), nullable=False),
        sa.Column('size', sa.Integer(), nullable=False),
        sa.Column('always_available', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ['classroom_id'], ['classrooms.id'], name=op.f('fk_class_files_classroom_id_classrooms'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['owner_id'], ['users.id'], name=op.f('fk_class_files_owner_id_users'), ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_class_files')),
    )
    for column in ('classroom_id', 'owner_id', 'digest'):
        op.create_index(op.f(f'ix_class_files_{column}'), 'class_files', [column])
    op.create_table(
        'step_marks',
        sa.Column('step_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('marked_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['step_id'], ['steps.id'], name=op.f('fk_step_marks_step_id_steps'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_step_marks_user_id_users'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('step_id', 'user_id', name=op.f('pk_step_marks')),
    )
    op.create_index(op.f('ix_step_marks_user_id'), 'step_marks', ['user_id'])
    op.add_column('steps', sa.Column('file_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f('fk_steps_file_id_class_files'), 'steps', 'class_files', ['file_id'], ['id'], ondelete='CASCADE'
    )
    op.create_index(op.f('ix_steps_file_id'), 'steps', ['file_id'])
    _check(AFTER)


def downgrade() -> None:
    # The version before cannot show them.
    op.execute("DELETE FROM steps WHERE kind IN ('file', 'reading')")
    op.execute("UPDATE steps SET settings = settings - 'mark' WHERE kind = 'note'")
    _check(BEFORE)
    op.drop_column('steps', 'file_id')
    op.drop_table('step_marks')
    op.drop_table('class_files')
