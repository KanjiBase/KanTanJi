"""Typed test questions accept more than one answer

Two columns on `test_questions`:

* `kana_answer`: the model answer written in kana, also accepted.
* `accepted_answers`: further accepted answers, plain or regular expressions.

Existing questions get NULL and `[]`, so they grade exactly as before.

Revision ID: 7b3e5d1c9a42
Revises: a6c2e9f04b18
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '7b3e5d1c9a42'
down_revision: Union[str, None] = 'a6c2e9f04b18'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('test_questions', sa.Column('kana_answer', sa.String(length=128), nullable=True))
    op.add_column(
        'test_questions',
        sa.Column(
            'accepted_answers',
            postgresql.JSONB(astext_type=sa.Text()),
            server_default='[]',
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column('test_questions', 'accepted_answers')
    op.drop_column('test_questions', 'kana_answer')
