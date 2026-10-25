"""The library comes only from KanjiBase: drop library decks seeded from JSON files

Before KanjiBase, the shared library was seeded from ``data/decks/*.json``.
Those decks are now gone from the repository, and nothing would ever update
them again, so they are removed: every library deck that does not mirror a
KanjiBase course (``kb_collection_id IS NULL``) is deleted.

What goes with them, through the existing ``ON DELETE CASCADE`` foreign keys:
their kanji and words, custom decks built from them, and deck homework set on
them (``assignments.deck_id`` is ``SET NULL``, so that homework stays but has no
deck). Personal and custom decks built from KanjiBase courses are untouched.

Not reversible: the rows are deleted, and the files they came from no longer
exist. ``downgrade`` only moves the revision pointer back.

Revision ID: a6c2e9f04b18
Revises: f3a91c6d2e57
"""

from typing import Sequence, Union

from alembic import op

revision: str = 'a6c2e9f04b18'
down_revision: Union[str, None] = 'f3a91c6d2e57'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DELETE FROM decks WHERE kind = 'library' AND kb_collection_id IS NULL")


def downgrade() -> None:
    # The JSON files the deleted decks came from are no longer part of the
    # project, so there is nothing to restore them from.
    pass
