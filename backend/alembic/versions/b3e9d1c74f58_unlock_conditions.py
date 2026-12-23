"""Units and steps can wait for something to be done first, and steps for a date

Revision ID: b3e9d1c74f58
Revises: a7d2c5e90b41
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'b3e9d1c74f58'
down_revision: Union[str, None] = 'a7d2c5e90b41'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = 'unlock_conditions'
ENDS = (
    ('unit_id', 'class_units'),
    ('step_id', 'steps'),
    ('needs_unit_id', 'class_units'),
    ('needs_step_id', 'steps'),
)


def upgrade() -> None:
    op.add_column('steps', sa.Column('opens_at', sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        TABLE,
        sa.Column('id', sa.Uuid(), nullable=False),
        *(sa.Column(column, sa.Uuid(), nullable=True) for column, _ in ENDS),
        sa.Column('handed_in', sa.Boolean(), nullable=False),
        sa.CheckConstraint('num_nonnulls(unit_id, step_id) = 1', name=op.f('ck_unlock_conditions_subject')),
        sa.CheckConstraint(
            'num_nonnulls(needs_unit_id, needs_step_id) = 1', name=op.f('ck_unlock_conditions_needs')
        ),
        *(
            sa.ForeignKeyConstraint(
                [column], [f'{table}.id'], name=op.f(f'fk_{TABLE}_{column}_{table}'), ondelete='CASCADE'
            )
            for column, table in ENDS
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_unlock_conditions')),
    )
    for column, _ in ENDS:
        op.create_index(op.f(f'ix_{TABLE}_{column}'), TABLE, [column])


def downgrade() -> None:
    op.drop_table(TABLE)
    op.drop_column('steps', 'opens_at')
