"""Streak chests: rarities, an inventory, practised days and chest drops

* `plants.rarity`: how rarely the item drops from a chest. Existing rows are
  `common` until the next seed reads the rarities from `plants.json`.
* `gardens.chests` / `gardens.chests_earned`: chests to open, and every chest
  ever earned (so a day is never paid twice).
* `garden_items.from_inventory`: placed from the inventory, so removing it
  puts it back there rather than refunding bamboo.
* `garden_inventory`: items owned but not in the scene.
* `practice_days`: per learner and local day, the practices that count
  towards the streak.
* `chest_drops`: what each opened chest gave.

Revision ID: 9c4e1b7a2d60
Revises: 7b3e5d1c9a42
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '9c4e1b7a2d60'
down_revision: Union[str, None] = '7b3e5d1c9a42'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'plants',
        sa.Column('rarity', sa.String(length=16), server_default='common', nullable=False),
    )
    op.add_column('gardens', sa.Column('chests', sa.Integer(), server_default='0', nullable=False))
    op.add_column(
        'gardens', sa.Column('chests_earned', sa.Integer(), server_default='0', nullable=False)
    )
    op.add_column(
        'garden_items',
        sa.Column('from_inventory', sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_table(
        'garden_inventory',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('plant_id', sa.String(length=64), nullable=False),
        sa.Column('count', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['plant_id'], ['plants.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['user_id'], ['gardens.user_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'plant_id'),
    )
    op.create_table(
        'practice_days',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('perfect', sa.Integer(), nullable=False),
        sa.Column('qualifying', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'day'),
    )
    op.create_table(
        'chest_drops',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('plant_id', sa.String(length=64), nullable=False),
        sa.Column('rarity', sa.String(length=16), nullable=False),
        sa.Column('opened_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['plant_id'], ['plants.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_chest_drops_user_id', 'chest_drops', ['user_id'])


def downgrade() -> None:
    op.drop_index('ix_chest_drops_user_id', table_name='chest_drops')
    op.drop_table('chest_drops')
    op.drop_table('practice_days')
    op.drop_table('garden_inventory')
    op.drop_column('garden_items', 'from_inventory')
    op.drop_column('gardens', 'chests_earned')
    op.drop_column('gardens', 'chests')
    op.drop_column('plants', 'rarity')
