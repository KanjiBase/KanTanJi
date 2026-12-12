"""Attempt limits on tests, and when students see their answers

* `tests.max_attempts`: how many times a student may hand the test in, counted
  separately on the Tests tab and in each piece of homework that sets it.
  NULL: no limit.
* `tests.results_shown`: when a student may read their paper back:
  `on_close` (once the test, or the homework, has closed), `after_last_attempt`
  (once they have used every attempt) or `after_submit` (straight away).

A new test shows answers on closing. An existing test with a deadline does too;
one without a deadline keeps showing them straight away, as it did, since it
never closes.

Revision ID: d8e2b5c1f493
Revises: c4f7a2e9b816
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'd8e2b5c1f493'
down_revision: Union[str, None] = 'c4f7a2e9b816'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('tests', sa.Column('max_attempts', sa.Integer(), nullable=True))
    op.add_column(
        'tests',
        sa.Column('results_shown', sa.String(length=24), server_default='on_close', nullable=False),
    )
    op.execute("UPDATE tests SET results_shown = 'after_submit' WHERE due_at IS NULL")


def downgrade() -> None:
    op.drop_column('tests', 'results_shown')
    op.drop_column('tests', 'max_attempts')
