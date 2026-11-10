"""Statistics: one row per graded answer

``answer_events`` keeps every answer the server grades — practice synced from a
device, homework, and each question of a test — with what was asked, what was
given, the credit, the kinds of mistake (``app.services.mistakes``) and the
kanji the mistake falls on. Statistics are aggregated from it on the fly.

The word is kept as a snapshot (``word``, ``reading``, ``meaning``), so a row
outlives its deck and a library resync. Nothing is backfilled: the answers
were never stored before.

Revision ID: c8f4a2e6b391
Revises: b7e3c9d15a24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = 'c8f4a2e6b391'
down_revision: Union[str, None] = 'b7e3c9d15a24'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'answer_events',
        sa.Column('id', sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('answered_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('source', sa.String(length=16), nullable=False),
        sa.Column('attempt_id', sa.Uuid(), nullable=False),
        sa.Column('deck_id', sa.Uuid(), nullable=True),
        sa.Column('assignment_id', sa.Uuid(), nullable=True),
        sa.Column('test_id', sa.Uuid(), nullable=True),
        sa.Column('question_id', sa.Uuid(), nullable=True),
        sa.Column('mode', sa.String(length=32), nullable=False),
        sa.Column('vocab_id', sa.Uuid(), nullable=True),
        sa.Column('kb_entity_id', sa.String(length=64), nullable=True),
        sa.Column('word', sa.Text(), nullable=False),
        sa.Column('reading', sa.Text(), nullable=False, server_default=''),
        sa.Column('meaning', sa.Text(), nullable=False, server_default=''),
        sa.Column('kanji', postgresql.ARRAY(sa.Text()), nullable=False, server_default='{}'),
        sa.Column('blamed', postgresql.ARRAY(sa.Text()), nullable=False, server_default='{}'),
        sa.Column('credit', sa.Float(), nullable=False),
        sa.Column('given', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('mistakes', postgresql.ARRAY(sa.Text()), nullable=False, server_default='{}'),
        sa.Column('confused_with', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['deck_id'], ['decks.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['assignment_id'], ['assignments.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['test_id'], ['tests.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['question_id'], ['test_questions.id'], ondelete='SET NULL'),
        sa.CheckConstraint('credit >= 0 AND credit <= 1', name='ck_answer_events_credit'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        'ix_answer_events_user_id_answered_at', 'answer_events', ['user_id', 'answered_at']
    )
    op.create_index(
        'ix_answer_events_kanji', 'answer_events', ['kanji'], postgresql_using='gin'
    )
    op.create_index(
        'ix_answer_events_test_id_question_id', 'answer_events', ['test_id', 'question_id']
    )
    # The foreign keys below are SET NULL on delete; without an index each
    # delete of a deck or homework would scan the whole table.
    op.create_index('ix_answer_events_deck_id', 'answer_events', ['deck_id'])
    op.create_index('ix_answer_events_assignment_id', 'answer_events', ['assignment_id'])
    op.create_index('ix_answer_events_question_id', 'answer_events', ['question_id'])


def downgrade() -> None:
    op.drop_index('ix_answer_events_question_id', table_name='answer_events')
    op.drop_index('ix_answer_events_assignment_id', table_name='answer_events')
    op.drop_index('ix_answer_events_deck_id', table_name='answer_events')
    op.drop_index('ix_answer_events_test_id_question_id', table_name='answer_events')
    op.drop_index('ix_answer_events_kanji', table_name='answer_events', postgresql_using='gin')
    op.drop_index('ix_answer_events_user_id_answered_at', table_name='answer_events')
    op.drop_table('answer_events')
