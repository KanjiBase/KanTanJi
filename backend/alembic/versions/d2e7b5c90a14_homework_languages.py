"""The languages the teacher allows in homework, in place of one default

Homework that had a language now allows only that one. Homework without one
keeps ``NULL``: set before there was a choice, any of its deck's languages
goes, as before.

Revision ID: d2e7b5c90a14
Revises: b8d4f1a7c360
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'd2e7b5c90a14'
down_revision: Union[str, None] = 'b8d4f1a7c360'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'assignments',
        sa.Column('meaning_languages', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.execute(
        "UPDATE assignments SET meaning_languages = jsonb_build_array(meaning_language) "
        "WHERE meaning_language IS NOT NULL"
    )
    op.drop_column('assignments', 'meaning_language')


def downgrade() -> None:
    op.add_column('assignments', sa.Column('meaning_language', sa.String(length=16), nullable=True))
    op.execute("UPDATE assignments SET meaning_language = meaning_languages ->> 0")
    op.drop_column('assignments', 'meaning_languages')
