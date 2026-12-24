"""Words suggested to KanjiBase

Revision ID: a9d4e7f2c816
Revises: e7b3c9a15d62
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'a9d4e7f2c816'
down_revision: Union[str, None] = 'e7b3c9a15d62'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'word_proposals',
        sa.Column('vocab_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('entity_id', sa.String(length=36), nullable=False),
        sa.Column('proposal_id', sa.Integer(), nullable=True),
        sa.Column('state', sa.String(length=16), nullable=False),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ['vocab_id'], ['vocab_items.id'], name=op.f('fk_word_proposals_vocab_id_vocab_items'), ondelete='CASCADE'
        ),
        sa.ForeignKeyConstraint(
            ['user_id'], ['users.id'], name=op.f('fk_word_proposals_user_id_users'), ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('vocab_id', name=op.f('pk_word_proposals')),
    )
    op.create_index(op.f('ix_word_proposals_user_id'), 'word_proposals', ['user_id'])
    op.create_index(op.f('ix_word_proposals_state'), 'word_proposals', ['state'])


def downgrade() -> None:
    op.drop_table('word_proposals')
