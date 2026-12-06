"""Lessons in personal decks

A personal deck may now be arranged into lessons, in the existing
``deck_lessons`` table. Its kanji name their lesson on ``deck_kanji`` as a
course's do; its words without kanji share one kana section, so each names its
own: ``vocab_items.lesson_id`` (null = the section's lesson, as for every
existing word).

Revision ID: a4d2b8c61e93
Revises: f1c6a8e3d527
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'a4d2b8c61e93'
down_revision: Union[str, None] = 'f1c6a8e3d527'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('vocab_items', sa.Column('lesson_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_vocab_items_lesson_id'), 'vocab_items', ['lesson_id'], unique=False)
    op.create_foreign_key(
        op.f('fk_vocab_items_lesson_id_deck_lessons'),
        'vocab_items',
        'deck_lessons',
        ['lesson_id'],
        ['id'],
        ondelete='SET NULL',
    )


def downgrade() -> None:
    op.drop_constraint(op.f('fk_vocab_items_lesson_id_deck_lessons'), 'vocab_items', type_='foreignkey')
    op.drop_index(op.f('ix_vocab_items_lesson_id'), table_name='vocab_items')
    op.drop_column('vocab_items', 'lesson_id')
