"""Every KanjiBase language's texts in the library, and a homework's language

Courses and lessons get their names per language, courses how complete each
language is, words and kanji their notes, words their example sentences.
Homework gets the language its meanings are set in.

``kb_revision_id`` of the synced courses is cleared: a course at the revision
KanjiBase is at is not fetched again, so the new columns would stay empty until
its next edit. The next sync then fills them, in place.

Revision ID: b8d4f1a7c360
Revises: a6c3e9f2b471
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'b8d4f1a7c360'
down_revision: Union[str, None] = 'a6c3e9f2b471'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

#: (table, column, empty value)
_TEXTS = (
    ('decks', 'titles', '{}'),
    ('decks', 'coverage', '[]'),
    ('deck_lessons', 'names', '{}'),
    ('kanji', 'notes', '{}'),
    ('vocab_items', 'notes', '{}'),
    ('vocab_items', 'examples', '[]'),
)


def upgrade() -> None:
    for table, column, empty in _TEXTS:
        op.add_column(
            table,
            sa.Column(column, postgresql.JSONB(astext_type=sa.Text()), server_default=empty, nullable=False),
        )
    op.add_column('assignments', sa.Column('meaning_language', sa.String(length=16), nullable=True))
    op.execute("UPDATE decks SET kb_revision_id = NULL WHERE kb_collection_id IS NOT NULL")


def downgrade() -> None:
    op.drop_column('assignments', 'meaning_language')
    for table, column, _ in reversed(_TEXTS):
        op.drop_column(table, column)
