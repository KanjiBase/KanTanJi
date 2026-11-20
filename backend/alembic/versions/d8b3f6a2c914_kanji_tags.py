"""KanjiBase's tags on kanji

KanjiBase now tags kanji (``jlpt:N5``, ``wk:1``, free tags) and words. A word's
tags join its existing ``vocab_items.labels``, which need no change; a kanji's
go on the shared, KanjiBase-owned ``kanji`` row, written by the library sync.

Revision ID: d8b3f6a2c914
Revises: a4d2b8c61e93
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'd8b3f6a2c914'
down_revision: Union[str, None] = 'a4d2b8c61e93'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'kanji',
        sa.Column('tags', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
    )


def downgrade() -> None:
    op.drop_column('kanji', 'tags')
