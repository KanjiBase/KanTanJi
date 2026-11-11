"""One deck shared with several classes

``decks.classroom_id`` held the one class a deck was shared with, so sharing
it with a second class moved it away from the first — taking its homework and
the custom decks students had built on it along. It becomes the link table
``deck_classrooms``, the same shape as ``test_classrooms`` and
``assignment_classrooms``. Existing shares are copied over.

Downgrade keeps one class per deck (its oldest link): a deck shared with
several classes loses the others.

The ``stats`` branch also revised ``b7e3c9d15a24``; the two are joined by the
merge revision ``e5b9d3f72c10``.

Revision ID: d2a7c4e19b85
Revises: b7e3c9d15a24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'd2a7c4e19b85'
down_revision: Union[str, None] = 'b7e3c9d15a24'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'deck_classrooms',
        sa.Column('deck_id', sa.Uuid(), nullable=False),
        sa.Column('classroom_id', sa.Uuid(), nullable=False),
        sa.Column(
            'shared_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(['deck_id'], ['decks.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['classroom_id'], ['classrooms.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('deck_id', 'classroom_id'),
    )
    op.create_index('ix_deck_classrooms_classroom_id', 'deck_classrooms', ['classroom_id'])
    op.execute(
        """
        INSERT INTO deck_classrooms (deck_id, classroom_id)
        SELECT id, classroom_id FROM decks WHERE classroom_id IS NOT NULL
        """
    )
    op.drop_index('ix_decks_classroom_id', table_name='decks')
    op.drop_constraint('fk_decks_classroom_id_classrooms', 'decks', type_='foreignkey')
    op.drop_column('decks', 'classroom_id')


def downgrade() -> None:
    op.add_column('decks', sa.Column('classroom_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(
        'fk_decks_classroom_id_classrooms', 'decks', 'classrooms', ['classroom_id'], ['id'],
        ondelete='SET NULL',
    )
    op.create_index('ix_decks_classroom_id', 'decks', ['classroom_id'])
    op.execute(
        """
        UPDATE decks SET classroom_id = first.classroom_id
        FROM (
            SELECT DISTINCT ON (deck_id) deck_id, classroom_id
            FROM deck_classrooms ORDER BY deck_id, shared_at, classroom_id
        ) AS first
        WHERE decks.id = first.deck_id
        """
    )
    op.drop_index('ix_deck_classrooms_classroom_id', table_name='deck_classrooms')
    op.drop_table('deck_classrooms')
