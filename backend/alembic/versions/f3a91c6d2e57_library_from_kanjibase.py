"""Library decks come from KanjiBase: courses with lessons, two languages, stable ids

* ``decks`` remembers which KanjiBase course (``kb_collection_id``) and release
  it mirrors, and can be archived when the course leaves the catalogue.
* ``deck_lessons`` holds a course's lessons; ``deck_kanji.lesson_id`` places
  each kanji in the first lesson that teaches it.
* ``vocab_items`` gains the KanjiBase id it mirrors, every language's meaning,
  labels, and the word's importance level in its course. ``kanji`` gains its
  meanings.
* ``assignments`` can be limited to some lessons and an importance level.

Existing rows keep working unchanged: the new columns default to "no
KanjiBase", "no lessons" and level 0.

Revision ID: f3a91c6d2e57
Revises: d5e2a8f0b913
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'f3a91c6d2e57'
down_revision: Union[str, None] = 'd5e2a8f0b913'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.add_column('decks', sa.Column('kb_collection_id', sa.String(length=36), nullable=True))
    op.add_column('decks', sa.Column('kb_release', sa.String(length=64), nullable=True))
    op.add_column('decks', sa.Column('kb_revision_id', sa.Integer(), nullable=True))
    op.add_column('decks', sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True))
    op.create_unique_constraint(op.f('uq_decks_kb_collection_id'), 'decks', ['kb_collection_id'])

    op.create_table(
        'deck_lessons',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('deck_id', sa.Uuid(), nullable=False),
        sa.Column('key', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=128), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ['deck_id'], ['decks.id'], name=op.f('fk_deck_lessons_deck_id_decks'), ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_deck_lessons')),
        sa.UniqueConstraint('deck_id', 'key', name='uq_deck_lessons_deck_id_key'),
    )
    op.create_index(op.f('ix_deck_lessons_deck_id'), 'deck_lessons', ['deck_id'], unique=False)

    op.add_column('deck_kanji', sa.Column('lesson_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f('fk_deck_kanji_lesson_id_deck_lessons'),
        'deck_kanji',
        'deck_lessons',
        ['lesson_id'],
        ['id'],
        ondelete='SET NULL',
    )
    op.create_index(op.f('ix_deck_kanji_lesson_id'), 'deck_kanji', ['lesson_id'], unique=False)

    op.add_column('vocab_items', sa.Column('kb_entity_id', sa.String(length=36), nullable=True))
    op.add_column('vocab_items', sa.Column('meanings', JSONB, nullable=False, server_default='{}'))
    op.add_column('vocab_items', sa.Column('labels', JSONB, nullable=False, server_default='[]'))
    op.add_column('vocab_items', sa.Column('level', sa.SmallInteger(), nullable=False, server_default='0'))
    op.create_index(op.f('ix_vocab_items_kb_entity_id'), 'vocab_items', ['kb_entity_id'], unique=False)

    op.add_column('kanji', sa.Column('meanings', JSONB, nullable=False, server_default='{}'))

    op.add_column('assignments', sa.Column('lesson_keys', JSONB, nullable=True))
    op.add_column('assignments', sa.Column('max_level', sa.SmallInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column('assignments', 'max_level')
    op.drop_column('assignments', 'lesson_keys')

    op.drop_column('kanji', 'meanings')

    op.drop_index(op.f('ix_vocab_items_kb_entity_id'), table_name='vocab_items')
    op.drop_column('vocab_items', 'level')
    op.drop_column('vocab_items', 'labels')
    op.drop_column('vocab_items', 'meanings')
    op.drop_column('vocab_items', 'kb_entity_id')

    op.drop_index(op.f('ix_deck_kanji_lesson_id'), table_name='deck_kanji')
    op.drop_constraint(op.f('fk_deck_kanji_lesson_id_deck_lessons'), 'deck_kanji', type_='foreignkey')
    op.drop_column('deck_kanji', 'lesson_id')

    op.drop_index(op.f('ix_deck_lessons_deck_id'), table_name='deck_lessons')
    op.drop_table('deck_lessons')

    op.drop_constraint(op.f('uq_decks_kb_collection_id'), 'decks', type_='unique')
    op.drop_column('decks', 'archived_at')
    op.drop_column('decks', 'kb_revision_id')
    op.drop_column('decks', 'kb_release')
    op.drop_column('decks', 'kb_collection_id')
