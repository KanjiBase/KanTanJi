"""Cards earned by practice: how many of each have been claimed

* `practice_card_claims`: per learner and card, how many common cards of a kanji
  they have claimed for practising it. What has been earned (one card for every
  `practice_card_answers` right answers on the kanji's words) is counted from
  `answer_events` whenever it is asked for, so nothing needs filling in: past
  practice counts from the start.

Revision ID: a6c3e9f2b471
Revises: d8e2b5c1f493
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'a6c3e9f2b471'
down_revision: Union[str, None] = 'd8e2b5c1f493'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'practice_card_claims',
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('card_id', sa.String(length=64), nullable=False),
        sa.Column('claimed', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ['user_id'], ['users.id'], name=op.f('fk_practice_card_claims_user_id_users'), ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('user_id', 'card_id', name=op.f('pk_practice_card_claims')),
    )


def downgrade() -> None:
    op.drop_table('practice_card_claims')
