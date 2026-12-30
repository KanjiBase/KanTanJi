"""flash cards of a day

How many were rated, which decides what they pay. Nobody had any before.

Revision ID: d4c8e1f60b27
Revises: b2f7d4a91c36
Create Date: 2026-12-23 22:59:35.677238
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd4c8e1f60b27'
down_revision: Union[str, None] = 'b2f7d4a91c36'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('practice_days', sa.Column('cards', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    op.drop_column('practice_days', 'cards')
