"""A class has a default meaning language

``NULL`` for the classes there are: their homework keeps following the
language its course is written in until the teacher chooses.

Revision ID: f3a9c6d1b728
Revises: d2e7b5c90a14
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'f3a9c6d1b728'
down_revision: Union[str, None] = 'd2e7b5c90a14'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('classrooms', sa.Column('meaning_language', sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column('classrooms', 'meaning_language')
