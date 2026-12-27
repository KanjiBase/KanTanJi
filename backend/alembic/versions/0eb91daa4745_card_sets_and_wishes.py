"""card games: which set tiers have paid, which wanted cards were claimed, karuta rounds a day

Revision ID: 0eb91daa4745
Revises: dd68c1f9942f
Create Date: 2026-12-26 21:36:25.237211
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0eb91daa4745'
down_revision: Union[str, None] = 'dd68c1f9942f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('card_set_rewards',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('set_key', sa.String(length=200), nullable=False),
    sa.Column('tier', sa.String(length=16), nullable=False),
    sa.Column('claimed_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_card_set_rewards_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'set_key', 'tier', name=op.f('pk_card_set_rewards'))
    )
    op.create_table('card_wishes',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('card_id', sa.String(length=64), nullable=False),
    sa.Column('claimed_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_card_wishes_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'day', name=op.f('pk_card_wishes'))
    )
    op.add_column('practice_days', sa.Column('karuta', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    op.drop_column('practice_days', 'karuta')
    op.drop_table('card_wishes')
    op.drop_table('card_set_rewards')
