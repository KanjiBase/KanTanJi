"""furigana guessed over the kanji of a learner's word

Revision ID: 19bef7bb051a
Revises: 0eb91daa4745
Create Date: 2026-12-27 17:28:17.008698
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '19bef7bb051a'
down_revision: Union[str, None] = '0eb91daa4745'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('vocab_items', sa.Column('furigana_auto', sa.Boolean(), server_default=sa.text('false'), nullable=False))


def downgrade() -> None:
    op.drop_column('vocab_items', 'furigana_auto')
