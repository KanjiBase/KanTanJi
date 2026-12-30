"""Quizzes being taken are kept in the database

Revision ID: a4e8b2d95c17
Revises: d7a3f1c94b28
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'a4e8b2d95c17'
down_revision: Union[str, None] = 'd7a3f1c94b28'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'quiz_sessions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('owner_id', sa.Uuid(), nullable=True),
        sa.Column('state', postgresql.JSONB(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_quiz_sessions_owner_id_users'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_quiz_sessions')),
    )
    op.create_index(op.f('ix_quiz_sessions_owner_id'), 'quiz_sessions', ['owner_id'])
    op.create_index(op.f('ix_quiz_sessions_created_at'), 'quiz_sessions', ['created_at'])


def downgrade() -> None:
    op.drop_table('quiz_sessions')
