"""Merge: statistics (answer_events) and decks shared with several classes

Both branches revise ``b7e3c9d15a24`` and touch different tables, so the merge
has nothing to reconcile: it only joins the two heads, so that
``alembic upgrade head`` runs both.

Revision ID: e5b9d3f72c10
Revises: c8f4a2e6b391, d2a7c4e19b85
"""

from typing import Sequence, Union

revision: str = 'e5b9d3f72c10'
down_revision: Union[str, Sequence[str], None] = ('c8f4a2e6b391', 'd2a7c4e19b85')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
