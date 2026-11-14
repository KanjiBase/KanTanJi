"""Homework on words with certain tags

``assignments.labels``: deck homework may practise only words carrying one of
these tags (KanjiBase's word labels, or a deck's own tags). Null, as for every
existing homework, means any word.

Revision ID: f1c6a8e3d527
Revises: e5b9d3f72c10
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'f1c6a8e3d527'
down_revision: Union[str, None] = 'e5b9d3f72c10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('assignments', sa.Column('labels', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('assignments', 'labels')
