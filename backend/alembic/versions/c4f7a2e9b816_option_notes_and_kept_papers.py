"""Notes on test options, and the paper kept with each attempt

* `test_options.note`: the teacher's note on why an option is wrong, shown to a
  student once the paper is in.
* `test_submissions.review` and `assignment_submissions.review`: the paper as
  it was sat and marked (questions, options, the answers given, the mistakes),
  so a student can read it back. A copy rather than a link, because editing a
  test rewrites its questions.

Existing options get no note and existing attempts an empty review: their
answers were never kept.

Revision ID: c4f7a2e9b816
Revises: b3d9f1e7a2c5
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'c4f7a2e9b816'
down_revision: Union[str, None] = 'b3d9f1e7a2c5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('test_options', sa.Column('note', sa.Text(), server_default='', nullable=False))
    for table in ('test_submissions', 'assignment_submissions'):
        op.add_column(
            table,
            sa.Column(
                'review',
                postgresql.JSONB(astext_type=sa.Text()),
                server_default='[]',
                nullable=False,
            ),
        )


def downgrade() -> None:
    op.drop_column('assignment_submissions', 'review')
    op.drop_column('test_submissions', 'review')
    op.drop_column('test_options', 'note')
