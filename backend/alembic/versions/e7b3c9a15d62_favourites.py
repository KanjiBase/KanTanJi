"""Words and kanji a learner starred

Revision ID: e7b3c9a15d62
Revises: d4c8e1f60b27
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'e7b3c9a15d62'
down_revision: Union[str, None] = 'd4c8e1f60b27'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'favourite_items',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('item', sa.String(length=100), nullable=False),
        sa.Column('starred', sa.Boolean(), nullable=False),
        sa.Column('changed_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ['user_id'], ['users.id'], name=op.f('fk_favourite_items_user_id_users'), ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('user_id', 'item', name=op.f('pk_favourite_items')),
    )


def downgrade() -> None:
    op.drop_table('favourite_items')
