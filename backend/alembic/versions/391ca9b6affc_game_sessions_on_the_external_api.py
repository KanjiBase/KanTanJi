"""game sessions on the external API

Revision ID: 391ca9b6affc
Revises: 9ebe1d8024e2
Create Date: 2026-12-28 15:40:21.397800
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '391ca9b6affc'
down_revision: Union[str, None] = '9ebe1d8024e2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('game_sessions',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('token_id', sa.Uuid(), nullable=True),
    sa.Column('app', sa.String(length=32), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('state', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('result', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.ForeignKeyConstraint(['token_id'], ['personal_tokens.id'], name=op.f('fk_game_sessions_token_id_personal_tokens'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_game_sessions_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_game_sessions'))
    )
    op.create_index(op.f('ix_game_sessions_user_id'), 'game_sessions', ['user_id'], unique=False)
    op.add_column('answer_events', sa.Column('app', sa.String(length=32), nullable=True))
    op.add_column('answer_events', sa.Column('moves_schedule', sa.Boolean(), server_default=sa.text('true'), nullable=False))
    op.add_column('practice_days', sa.Column('game_bamboo', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    op.drop_column('practice_days', 'game_bamboo')
    op.drop_column('answer_events', 'moves_schedule')
    op.drop_column('answer_events', 'app')
    op.drop_index(op.f('ix_game_sessions_user_id'), table_name='game_sessions')
    op.drop_table('game_sessions')
