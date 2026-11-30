"""Collectible cards, and chests of several kinds

* ``user_cards``: the copies of each card a user owns, per rarity.
* ``chest_drops`` records cards as well as garden items: ``plant_id`` may now
  be null, with ``card_id`` set instead, and ``chest`` says which kind of
  chest it came from (every existing row was a streak chest).

Downgrade drops the cards: ``user_cards`` and every card row of
``chest_drops``.

Revision ID: c7e5a1d93f24
Revises: d8b3f6a2c914
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'c7e5a1d93f24'
down_revision: Union[str, None] = 'd8b3f6a2c914'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'user_cards',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('card_id', sa.String(length=64), nullable=False),
        sa.Column('rarity', sa.String(length=16), nullable=False),
        sa.Column('count', sa.Integer(), nullable=False),
        sa.Column('first_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ['user_id'], ['users.id'], name=op.f('fk_user_cards_user_id_users'), ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('user_id', 'card_id', 'rarity', name=op.f('pk_user_cards')),
    )
    op.alter_column('chest_drops', 'plant_id', existing_type=sa.String(length=64), nullable=True)
    op.add_column('chest_drops', sa.Column('card_id', sa.String(length=64), nullable=True))
    op.add_column(
        'chest_drops',
        sa.Column('chest', sa.String(length=32), server_default='streak', nullable=False),
    )


def downgrade() -> None:
    op.execute('DELETE FROM chest_drops WHERE plant_id IS NULL')
    op.drop_column('chest_drops', 'chest')
    op.drop_column('chest_drops', 'card_id')
    op.alter_column('chest_drops', 'plant_id', existing_type=sa.String(length=64), nullable=False)
    op.drop_table('user_cards')
