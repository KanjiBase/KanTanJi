"""Lessons in custom decks

A deck built in the deck builder may now be split into lessons of its own.
The lessons are ``deck_lessons`` rows of the custom deck, as for any deck. What
is in each is kept apart, because a custom deck's sections are its sources'
rows:

* ``deck_lesson_kanji``: the lesson each of its kanji is in, by the shared
  ``kanji`` row (a kanji taken from two sources is one entry);
* ``deck_lesson_vocab``: the lesson each of its words without kanji is in.

Downgrade drops both tables and every custom deck's lessons with them.

Revision ID: b3d9f1e7a2c5
Revises: e2a7c4f81b36
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'b3d9f1e7a2c5'
down_revision: Union[str, None] = 'e2a7c4f81b36'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'deck_lesson_kanji',
        sa.Column('deck_id', sa.Uuid(), nullable=False),
        sa.Column('kanji_id', sa.Integer(), nullable=False),
        sa.Column('lesson_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ['deck_id'], ['decks.id'], name=op.f('fk_deck_lesson_kanji_deck_id_decks'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['kanji_id'], ['kanji.id'], name=op.f('fk_deck_lesson_kanji_kanji_id_kanji'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['lesson_id'],
            ['deck_lessons.id'],
            name=op.f('fk_deck_lesson_kanji_lesson_id_deck_lessons'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('deck_id', 'kanji_id', name=op.f('pk_deck_lesson_kanji')),
    )
    op.create_index(op.f('ix_deck_lesson_kanji_lesson_id'), 'deck_lesson_kanji', ['lesson_id'], unique=False)

    op.create_table(
        'deck_lesson_vocab',
        sa.Column('deck_id', sa.Uuid(), nullable=False),
        sa.Column('vocab_item_id', sa.Uuid(), nullable=False),
        sa.Column('lesson_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ['deck_id'], ['decks.id'], name=op.f('fk_deck_lesson_vocab_deck_id_decks'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['vocab_item_id'],
            ['vocab_items.id'],
            name=op.f('fk_deck_lesson_vocab_vocab_item_id_vocab_items'),
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['lesson_id'],
            ['deck_lessons.id'],
            name=op.f('fk_deck_lesson_vocab_lesson_id_deck_lessons'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('deck_id', 'vocab_item_id', name=op.f('pk_deck_lesson_vocab')),
    )
    op.create_index(op.f('ix_deck_lesson_vocab_lesson_id'), 'deck_lesson_vocab', ['lesson_id'], unique=False)
    op.create_index(
        op.f('ix_deck_lesson_vocab_vocab_item_id'), 'deck_lesson_vocab', ['vocab_item_id'], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_deck_lesson_vocab_vocab_item_id'), table_name='deck_lesson_vocab')
    op.drop_index(op.f('ix_deck_lesson_vocab_lesson_id'), table_name='deck_lesson_vocab')
    op.drop_table('deck_lesson_vocab')
    op.drop_index(op.f('ix_deck_lesson_kanji_lesson_id'), table_name='deck_lesson_kanji')
    op.drop_table('deck_lesson_kanji')
    # The custom decks' lessons themselves, now that nothing says what is in them.
    op.execute(
        "DELETE FROM deck_lessons WHERE deck_id IN (SELECT id FROM decks WHERE kind = 'custom')"
    )
