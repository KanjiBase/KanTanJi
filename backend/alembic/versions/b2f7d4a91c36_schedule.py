"""What each learner knows by now, item by item

Both tables start empty: a learner's are worked out from ``answer_events`` the
first time they are asked for (``ScheduleService``).

Revision ID: b2f7d4a91c36
Revises: a4e8b2d95c17
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b2f7d4a91c36'
down_revision: Union[str, None] = 'a4e8b2d95c17'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'item_schedules',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('item', sa.Text(), nullable=False),
        sa.Column('skill', sa.String(length=16), nullable=False),
        sa.Column('stability', sa.Float(), nullable=False),
        sa.Column('difficulty', sa.Float(), nullable=False),
        sa.Column('last_reviewed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('reviews', sa.Integer(), nullable=False),
        sa.Column('lapses', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_item_schedules_user_id_users'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'item', 'skill', name=op.f('pk_item_schedules'))
    )
    op.create_table(
        'schedule_builds',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_schedule_builds_user_id_users'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', name=op.f('pk_schedule_builds'))
    )
    op.create_index('ix_answer_events_user_id_item_skill', 'answer_events', ['user_id', 'item', 'skill'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_answer_events_user_id_item_skill', table_name='answer_events')
    op.drop_table('schedule_builds')
    op.drop_table('item_schedules')
