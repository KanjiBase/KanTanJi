"""Chests given and not opened yet, per kind

* ``owned_chests``: how many of each kind of chest (``data/chests.json``) a
  user has been given and not opened, so far the card chest that every
  finished practice gives. The streak chest stays counted on ``gardens``.

Downgrade drops the table, and with it every unopened chest in it.

Revision ID: e2a7c4f81b36
Revises: c7e5a1d93f24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'e2a7c4f81b36'
down_revision: Union[str, None] = 'c7e5a1d93f24'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'owned_chests',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('chest_id', sa.String(length=32), nullable=False),
        sa.Column('count', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ['user_id'], ['gardens.user_id'], name=op.f('fk_owned_chests_user_id_gardens'), ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('user_id', 'chest_id', name=op.f('pk_owned_chests')),
    )


def downgrade() -> None:
    op.drop_table('owned_chests')
